# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Watches the open file and keeps the server's store up to date. Everything here runs on Blender's main thread, a little at
a time (pump), except the packing of what it read (pack.py), which has a thread of its own."""
import collections
import math
import os
import queue
import struct
import threading
import time
import traceback

import bpy
import numpy as np
from mathutils import Matrix

from . import animation, axes, look, materials, pack
from .server import K_VIEW, K_WEIGHTS, Link

MESH_TYPES = {"MESH", "CURVE", "CURVES", "SURFACE", "FONT", "META"}
KINDS = {"LIGHT": "light", "CAMERA": "camera", "EMPTY": "empty", "ARMATURE": "armature"}
LIGHTS = {"POINT": "point", "SUN": "sun", "SPOT": "spot", "AREA": "area"}
POLL = 0.5               # seconds between looks at what Blender doesn't announce (custom properties, painted images)
PAINT = 2.0              # seconds between whole looks at a picture with unsaved changes


listeners = []           # functions (name, value) of other scripts: they hear what a game sends with blender_send()


def uid(id_block):
    return id_block.original.session_uid if id_block is not None else 0


def clean(value, depth=0):
    """A custom property as JSON, or None."""
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else 0.0
    if hasattr(value, "to_dict") and depth < 4:
        value = value.to_dict()
    if isinstance(value, dict):
        return {str(k): clean(v, depth + 1) for k, v in value.items()} if depth < 4 else None
    if hasattr(value, "to_list"):
        value = value.to_list()
    if isinstance(value, (list, tuple)):
        return [clean(v, depth + 1) for v in value]
    if isinstance(value, bpy.types.ID):
        return value.name
    return None


def custom_properties(*blocks):
    """[[name, value], ...]; a later block wins over an earlier one."""
    out = {}
    for block in blocks:
        if block is None:
            continue
        for k in block.keys():
            if not k.startswith("_") and k != "cycles":
                v = clean(block[k])
                if v is not None:
                    out[k] = v
    return [[k, v] for k, v in out.items()]


def handler(f):
    """A function Blender keeps when another file is opened (a method can't carry that mark)."""
    def call(*args):
        f(*args)
    return bpy.app.handlers.persistent(call)


class Worker:
    """One thread that packs what the main thread has read."""

    def __init__(self):
        self.jobs = queue.Queue()
        self.busy = set()
        self.errors = collections.deque(maxlen=20)
        self.thread = threading.Thread(target=self._run, name="gmblender-pack", daemon=True)
        self.thread.start()

    def add(self, key, job):
        self.busy.add(key)
        self.jobs.put((key, job))

    def _run(self):
        while True:
            key, job = self.jobs.get()
            if job is None:
                return
            try:
                job()
            except Exception as e:      # one bad mesh must not end the link
                self.errors.append("%s: %s: %s" % (key, type(e).__name__, e))
            self.busy.discard(key)

    def stop(self):
        self.jobs.put((None, None))


class Session:
    def __init__(self, port, everywhere=False, code="", tokens=None, save_token=None, image_limit=2048):
        info = {"blender": bpy.app.version_string}
        self.link = Link(port, everywhere, code, tokens, info, save_token)
        self.link.start()
        self.worker = Worker()
        self.image_limit = image_limit
        self.guard = False           # true while we change something ourselves
        self.stats = {"pump_ms": 0.0, "worst_ms": 0.0, "read_ms": 0.0, "pack_ms": 0.0}
        self.warnings = {}           # name -> [texts]
        self.baked = {}              # (action uid, rig uid) -> (signature, (frames, bones, 12) float32)
        self.view = None
        self.reset()
        h = bpy.app.handlers
        self.handlers = [(where, handler(f)) for where, f in (
            (h.depsgraph_update_post, self._on_update), (h.frame_change_post, self._on_frame),
            (h.undo_post, self._on_reset), (h.redo_post, self._on_reset), (h.load_post, self._on_load))]
        for where, f in self.handlers:
            where.append(f)

    def stop(self):
        for where, f in self.handlers:
            if f in where:
                where.remove(f)
        self.worker.stop()
        self.link.stop()

    # -- what changed ------------------------------------------------------------------------------------------------
    def reset(self):
        """Look at everything again. What didn't really change isn't sent again."""
        self.objects = {}            # uid -> Object, as of the last list
        self.sources = set()         # objects that are only there to be copied by instances
        self.instancers = []
        self.mesh_key = {}           # object uid -> mesh key
        self.users = {}              # mesh key -> object uid that stands for it
        self.dirty_objects = set()
        self.objects_left = 0        # how many of them the last slice left
        self.routine = set()         # objects to look at without a reason, when nothing else waits
        self.groups = {}             # object uid -> names of its collections
        self.dirty_meshes = {}       # mesh key -> when it changed
        self.dirty_data = set()
        self.dirty_materials = set()
        self.dirty_images = set()
        self.dirty_rigs = set()
        self.dirty_clips = collections.OrderedDict()
        self.materials = {}          # uid -> Material in use
        self.material_images = {}    # material uid -> {image uid: Image}
        self.images = {}             # uid -> Image
        self.image_sign = {}
        self.image_seen = {}
        self.inverse_rest = {}
        self.last_move = {}
        self.binds = {}
        self.mesh_cost = {}          # mesh key -> (seconds its last read took, when)
        self.clip_job = None
        self.look_sign = None
        self.moving = set()          # objects whose matrices changed; moved: look at all of them
        self.list_changed = self.moved = self.posed = self.scene_changed = self.selection_changed = True
        self.clips_changed = True
        self.fresh = True            # drop what the store has and the file hasn't
        self.last_poll = 0.0
        self.poll_cost = 0.0
        self.again = 0.0             # when to look at every place once more

    def _on_update(self, scene=None, dg=None):
        if not self.guard and dg is not None:
            self._updates(dg, False)

    def _on_frame(self, scene=None, dg=None):
        if self.guard:
            return
        self.posed = True
        if dg is not None:
            self._updates(dg, True)
        else:
            self.moved = True

    def _on_reset(self, *args):
        self.reset()

    def _on_load(self, *args):
        self.baked.clear()
        self.warnings.clear()
        self.link.clear()
        self.reset()

    def _updates(self, dg, playing):
        now = time.monotonic()
        for u in dg.updates:
            block = u.id.original
            i = block.session_uid
            if isinstance(block, bpy.types.Object):
                if u.is_updated_transform:
                    self.moving.add(i)         # (if something else changed as well, the next routine look finds it)
                else:
                    self.dirty_objects.add(i)
                if block.type == "ARMATURE":
                    self.posed = True
                elif u.is_updated_geometry and block.type in MESH_TYPES and not self.deforms(block):
                    self.moving.add(i)         # copies made by geometry nodes
                    self.dirty_meshes.setdefault(self.mesh_key.get(i, ""), now)
            elif isinstance(block, (bpy.types.Mesh, bpy.types.Curve, bpy.types.MetaBall, bpy.types.Key)):
                self.posed = True
                if not playing and (u.is_updated_geometry or u.is_updated_shading):
                    self.dirty_data.add(uid(block.user) if isinstance(block, bpy.types.Key) else i)
            elif isinstance(block, bpy.types.Material):
                self.dirty_materials.add(i)
            elif isinstance(block, bpy.types.ShaderNodeTree):
                if not block.is_embedded_data:
                    self.dirty_materials.update(self.materials)
            elif isinstance(block, (bpy.types.Light, bpy.types.Camera)):
                self.dirty_data.add(i)
            elif isinstance(block, bpy.types.World):
                self.scene_changed = True
            elif isinstance(block, bpy.types.Armature):
                if not playing:
                    self.dirty_data.add(i)
                self.posed = True
            elif isinstance(block, bpy.types.Image):
                self.dirty_images.add(i)
            elif isinstance(block, bpy.types.Action):
                self.clips_changed = True
            elif isinstance(block, (bpy.types.Scene, bpy.types.Collection)):
                self.list_changed = self.scene_changed = self.selection_changed = True

    # -- objects -----------------------------------------------------------------------------------------------------
    @staticmethod
    def armature_of(ob):
        """The armature modifier that deforms this mesh with vertex groups, or None."""
        if ob.type != "MESH":
            return None
        for m in ob.modifiers:
            if m.type == "ARMATURE" and m.object is not None and m.show_viewport and m.use_vertex_groups:
                return m
        return None

    def deforms(self, ob):
        """True when the game deforms the mesh by itself: a new pose or shape key value sends no vertices."""
        return self.armature_of(ob) is not None or (ob.type == "MESH" and ob.data.shape_keys is not None)

    @staticmethod
    def key_of(ob):
        """Objects with the same data and no modifiers share one mesh."""
        own = any(m.show_viewport for m in ob.modifiers) or (ob.type == "MESH" and ob.data.shape_keys is not None)
        return "o%d" % uid(ob) if own or ob.type == "META" else "d%d" % uid(ob.data)

    def _refresh_list(self, context):
        layer = context.view_layer
        found = {uid(o): o for o in layer.objects}
        self.instancers = [o for o in found.values()
                           if o.is_instancer or any(m.type == "NODES" and m.show_viewport for m in o.modifiers)]
        sources = {}
        if self.instancers:
            for inst in context.evaluated_depsgraph_get().object_instances:
                if inst.is_instance and inst.object is not None and inst.object.type in MESH_TYPES:
                    o = inst.object.original
                    if uid(o) not in found:
                        sources[uid(o)] = o
        self.sources = set(sources)
        found.update(sources)
        gone = set(self.objects) - set(found)
        if self.fresh:
            gone |= {int(k) for k in self.link.keys("move")} - set(found)
        for i in gone:
            for kind in ("object", "copies", "move", "rig", "pose", "weights"):
                self.link.drop(kind, i)
            self.last_move.pop(i, None)
            self.mesh_key.pop(i, None)
        new = set(found) - set(self.objects)
        self.objects = found
        self._refresh_groups(context.scene)
        self.dirty_objects |= set(found)       # visibility, parents and names cost little
        if new or gone:
            self.moved = self.posed = self.clips_changed = True
        self._refresh_meshes()
        data = {uid(o.data) for o in found.values() if o.type in ("LIGHT", "CAMERA")}
        for kind in ("light", "camera"):
            for k in self.link.keys(kind):
                if int(k) not in data:
                    self.link.drop(kind, k)

    def _refresh_groups(self, scene):
        """The collections of every object: Object.users_collection looks through the whole file each time."""
        groups = {}
        for c in [scene.collection] + list(bpy.data.collections):
            for o in c.objects:
                groups.setdefault(uid(o), []).append(c.name)
        self.groups = groups

    def _refresh_meshes(self):
        users, used = {}, {}
        for i, o in self.objects.items():
            if o.type in MESH_TYPES:
                key = self.key_of(o)
                if self.mesh_key.get(i) != key:
                    self.mesh_key[i] = key
                    self.dirty_objects.add(i)
                users.setdefault(key, i)
                for s in o.material_slots:
                    if s.material is not None:
                        used[uid(s.material)] = s.material
        old, old_materials = set(self.users), set(self.materials)
        if self.fresh:
            self.fresh = False
            old |= set(self.link.keys("mesh"))
            old_materials |= {int(k) for k in self.link.keys("material")}
            self.dirty_meshes.update((k, 0.0) for k in users)
            self.dirty_materials |= set(used)
        for key in old - set(users):
            self.link.drop("mesh", key)
            self.dirty_meshes.pop(key, None)
        for key in set(users) - old:
            self.dirty_meshes[key] = 0.0
        for i in old_materials - set(used):
            self.link.drop("material", i)
        self.dirty_materials |= set(used) - old_materials
        self.users, self.materials = users, used

    def _object(self, i, o, layer):
        parent = o.parent if o.parent is not None and uid(o.parent) in self.objects else None
        kind = "mesh" if o.type in MESH_TYPES else KINDS.get(o.type, "other")
        source = i in self.sources
        d = {"name": o.name, "kind": kind, "parent": uid(parent),
             "shown": not source and bool(o.visible_get(view_layer=layer))}
        if source:
            d["source"] = True
        if parent is not None and o.parent_type == "BONE" and parent.type == "ARMATURE":
            d["bone"] = parent.data.bones.find(o.parent_bone)
        if kind == "mesh":
            d["mesh"] = self.mesh_key[i]
            d["mats"] = [uid(s.material) for s in o.material_slots] or [0]
            arm = self.armature_of(o)
            if arm is not None and uid(arm.object) in self.objects:
                d["rig"] = uid(arm.object)
                d["bind"] = self.binds.get(i) or [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
        elif kind in ("light", "camera"):
            d["data"] = uid(o.data)
        elif kind == "empty":
            d["empty"] = o.empty_display_type.lower()
            d["size"] = round(o.empty_display_size, 6)
        props = custom_properties(o.data, o)
        if props:
            d["props"] = props
        d["groups"] = self.groups.get(i, [])
        body = o.rigid_body
        if body is not None:
            d["body"] = {"type": body.type.lower(), "shape": body.collision_shape.lower(), "mass": round(body.mass, 6),
                         "grip": round(body.friction, 6), "bounce": round(body.restitution, 6),
                         "kinematic": body.kinematic}
        self.link.put("object", i, d)

    def _matrices(self, context, which=None):
        """The matrix in its parent's space of every object, or of some; sends those that moved."""
        objects = self.objects
        out, far = {}, (1e30,) * 12
        if which is not None and any(i in objects and objects[i].type == "ARMATURE" for i in which):
            which = None             # meshes bound to it depend on its place
        for i in list(objects) if which is None else which:
            o = objects.get(i)
            if o is None:
                continue
            world = o.matrix_world
            p = o.parent
            if p is not None and uid(p) in objects:
                base = p.matrix_world
                if o.parent_type == "BONE" and p.type == "ARMATURE" and o.parent_bone in p.pose.bones:
                    base = base @ p.pose.bones[o.parent_bone].matrix
                local = base.inverted_safe() @ world
            else:
                local = world
            out[i] = axes.matrix(local)
            arm = self.armature_of(o)
            if arm is not None:
                bind = [round(x, 6) + 0.0 for x in axes.matrix(arm.object.matrix_world.inverted_safe() @ world)]
                if self.binds.get(i) != bind:
                    self.binds[i] = bind
                    self.dirty_objects.add(i)
        if out:         # compared all at once: one by one takes longer than everything else here
            last = self.last_move
            new = np.array(list(out.values()), np.float64)
            off = np.abs(new - np.array([last.get(i, far) for i in out])).max(axis=1) > 1e-6
            changed = [i for i, is_off in zip(out, off.tolist()) if is_off]
            for i in changed:
                last[i] = out[i]
            self.link.put_many("move", {i: struct.pack("<I12f", i, *out[i]) for i in changed})
        if self.instancers:
            found = {}
            for inst in context.evaluated_depsgraph_get().object_instances:
                if inst.is_instance and inst.parent is not None and inst.object.type in MESH_TYPES:
                    owner = inst.parent.original
                    local = owner.matrix_world.inverted_safe() @ inst.matrix_world
                    found.setdefault(uid(owner), []).append([uid(inst.object)] + [round(x, 5) for x in axes.matrix(local)])
            for o in self.instancers:
                i = uid(o)
                if i in found:
                    self.link.put("copies", i, {"copies": found[i]})
                else:
                    self.link.drop("copies", i)

    def _poses(self, context):
        dg = context.evaluated_depsgraph_get()
        for i, o in self.objects.items():
            if o.type == "ARMATURE":
                bones = o.data.bones
                if i in self.dirty_rigs or len(self.inverse_rest.get(i, "x")) != len(bones):
                    self.dirty_rigs.discard(i)
                    self.inverse_rest[i] = np.linalg.inv(animation.rest_matrices(bones)) if len(bones) else np.zeros((0, 4, 4))
                    self.link.put("rig", i, animation.rig(o))
                if len(bones) and o.mode != "EDIT" and len(o.pose.bones) == len(bones):
                    p = animation.pose(o.evaluated_get(dg), self.inverse_rest[i])
                    self.link.put("pose", i, struct.pack("<II", i, len(p)) + np.round(p, 6).tobytes())
            elif o.type == "MESH" and o.data.shape_keys is not None:
                values = [0.0 if b.mute else b.value for b in o.data.shape_keys.key_blocks][1:]
                self.link.put("weights", i, struct.pack("<BBHI%df" % len(values), K_WEIGHTS, 0, len(values), i, *values))

    # -- meshes ------------------------------------------------------------------------------------------------------
    def _read_mesh(self, o, context):
        """Reads an object's mesh into arrays."""
        raw = pack.Raw()
        raw.slots = max(1, len(o.material_slots))
        arm = self.armature_of(o)
        shapes = o.type == "MESH" and o.data.shape_keys is not None
        others = [m for m in o.modifiers if m.show_viewport and m != arm]
        owner = None
        if o.mode == "EDIT" and (arm is not None or shapes):
            o.update_from_editmode()
        if (arm is not None or shapes) and (shapes or not others):
            mesh = o.data            # as modelled: the game adds the pose and the shape keys
            if shapes and others:
                self.warnings[o.name] = ["modifiers on a mesh with shape keys can't be shown"]
        elif arm is not None:
            # the other modifiers without the armature's: it is switched off for a moment
            self.guard = True
            arm.show_viewport = False
            try:
                owner = o.evaluated_get(context.evaluated_depsgraph_get())
                mesh = owner.to_mesh()
            finally:
                arm.show_viewport = True
                self.guard = False
        else:
            owner = o.evaluated_get(context.evaluated_depsgraph_get())
            mesh = owner.to_mesh()
        if mesh is None:
            raw.co = np.zeros((0, 3), np.float32)
            raw.tri_verts = raw.tri_loops = np.zeros((0, 3), np.int32)
            return raw

        def get(where, name, shape, kind=np.float32):
            a = np.empty(shape, kind)
            where.foreach_get(name, a.reshape(-1))
            return a
        try:
            n, loops = len(mesh.vertices), len(mesh.loops)
            # through the attributes: 10 to 100 times faster than mesh.vertices and mesh.loops (with np.intc, not np.int32,
            # which Blender on Windows takes for another type and converts number by number)
            raw.co = get(mesh.attributes["position"].data, "vector", (n, 3)) if n else np.zeros((0, 3), np.float32)
            # the triangles' own tables are slow to read: what can be worked out from others is (pack.triangles)
            raw.corner_verts = get(mesh.attributes[".corner_vert"].data, "value", (loops,), np.intc) if loops else np.zeros(0, np.intc)
            raw.face_start = get(mesh.polygons, "loop_start", (len(mesh.polygons),), np.intc)
            sizes = np.diff(np.append(raw.face_start, loops))
            if len(sizes) and (sizes.max() > 4 or sizes.min() < 3):
                mesh.calc_loop_triangles()
                tris = mesh.loop_triangles
                raw.tri_loops = get(tris, "loops", (len(tris), 3), np.intc)
            at = mesh.attributes.get("material_index")
            if raw.slots > 1 and at is not None and at.domain == "FACE":
                raw.face_slot = get(at.data, "value", (len(mesh.polygons),), np.intc)
            raw.normals = get(mesh.corner_normals, "vector", (loops, 3))
            layers = [l for l in mesh.uv_layers if l.active_render] or list(mesh.uv_layers)
            if layers and loops:
                raw.uv = get(layers[0].uv, "vector", (loops, 2))
            colours = mesh.color_attributes
            if len(colours):
                c = colours[max(0, min(colours.render_color_index, len(colours) - 1))]
                raw.colour_per_vertex = c.domain == "POINT"
                if len(c.data) == (n if raw.colour_per_vertex else loops):
                    raw.colour = get(c.data, "color", (len(c.data), 4))
            if arm is not None:
                self._read_weights(o, mesh, arm.object, raw)
            if shapes:
                blocks = list(o.data.shape_keys.key_blocks)
                places = {b.name: get(b.data, "co", (n, 3)) for b in blocks}
                raw.co = places[blocks[0].name].copy()
                raw.keys = [(b.name, places[b.name] - places[(b.relative_key or blocks[0]).name]) for b in blocks[1:]]
        finally:
            if owner is not None:
                owner.to_mesh_clear()
        return raw

    @staticmethod
    def _read_weights(o, mesh, arm, raw):
        bones = arm.data.bones
        bone_of = [bones.find(g.name) for g in o.vertex_groups]
        bone_of = [b if b >= 0 and bones[b].use_deform else -1 for b in bone_of]
        n = len(mesh.vertices)
        joints, weights = [-1] * (n * 4), [0.0] * (n * 4)
        count = len(bone_of)
        for at, v in enumerate(mesh.vertices):           # Blender has no faster way to read vertex groups
            found = [(g.weight, bone_of[g.group]) for g in v.groups if g.group < count and bone_of[g.group] >= 0 and g.weight > 0]
            if len(found) > 4:
                found.sort(reverse=True)
                del found[4:]
            at *= 4
            for w, b in found:
                joints[at], weights[at] = b, w
                at += 1
        raw.joints = np.array(joints, np.int32).reshape(n, 4)
        raw.weights = np.array(weights, np.float32).reshape(n, 4)

    def _one_mesh(self, context):
        """Reads the mesh that has waited longest, when its turn has come. Returns True when it read one."""
        now = time.monotonic()
        for key, _since in sorted(self.dirty_meshes.items(), key=lambda kv: kv[1]):
            o = self.objects.get(self.users.get(key, 0))
            if o is None:
                del self.dirty_meshes[key]
                continue
            cost, last = self.mesh_cost.get(key, (0.0, 0.0))
            # a heavy mesh that keeps changing takes at most a fifth of Blender's time
            if key in self.worker.busy or now - last < cost * 4:
                continue
            del self.dirty_meshes[key]
            start = time.perf_counter()
            raw = self._read_mesh(o, context)
            spent = time.perf_counter() - start
            self.mesh_cost[key] = (spent, time.monotonic())
            self.stats["read_ms"] = spent * 1000

            def job():
                begin = time.perf_counter()
                d, blobs = pack.pack(raw)
                self.link.put("mesh", key, d, blobs)
                self.stats["pack_ms"] = (time.perf_counter() - begin) * 1000
            self.worker.add(key, job)
            return True
        return False

    # -- materials, images, lights, cameras, scene -------------------------------------------------------------------
    def _material(self, i, mat):
        d, images = materials.read(mat)
        props = custom_properties(mat)
        if props:
            d["props"] = props
        if d.get("warn"):
            self.warnings[mat.name] = d["warn"]
        else:
            self.warnings.pop(mat.name, None)
        d["images"] = [[use, uid(img), channel] for use, (img, channel) in images.items()]
        self.material_images[i] = {uid(img): img for img, _ in images.values()}
        self.link.put("material", i, d)

    def _refresh_images(self):
        self.material_images = {k: v for k, v in self.material_images.items() if k in self.materials}
        used = {}
        for found in self.material_images.values():
            used.update(found)
        for k in self.link.keys("image"):
            if int(k) not in used:
                self.link.drop("image", k)
                self.image_sign.pop(int(k), None)
        self.dirty_images |= set(used) - set(self.images)
        self.images = used

    @staticmethod
    def _image_signature(img):
        """A few pixels: enough to notice most changes that Blender doesn't announce."""
        w, h = img.size
        if not w or not h:
            return None
        step = max(1, (w * h) // 61) * 4
        px = img.pixels
        return (w, h, img.filepath, tuple(round(px[k], 4) for k in range(0, w * h * 4, step)))

    def _image(self, i, img):
        w, h = img.size
        if not w or not h:
            self.warnings[img.name] = ["the picture can't be read"]
            return
        values = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(values)
        limit, plain, name = self.image_limit, not img.is_float, img.name

        def job():
            a = pack.shrink(pack.pixels(values, w, h, plain), limit)
            self.link.put("image", i, {"name": name, "w": int(a.shape[1]), "h": int(a.shape[0]),
                                       "clear": bool((a[..., 3] < 255).any())}, {"px": a.tobytes()})
        self.worker.add("image%d" % i, job)

    def _light(self, o):
        lamp = o.data
        colour = list(lamp.color)
        if getattr(lamp, "use_temperature", False):
            colour = [a * b for a, b in zip(colour, lamp.temperature_color)]
        d = {"name": lamp.name, "type": LIGHTS.get(lamp.type, "point"), "colour": [round(c, 6) for c in colour],
             "energy": lamp.energy * 2.0 ** getattr(lamp, "exposure", 0.0), "radius": getattr(lamp, "shadow_soft_size", 0.0)}
        if lamp.type == "SPOT":
            d["angle"], d["blend"] = math.degrees(lamp.spot_size), lamp.spot_blend
        if lamp.type == "AREA":
            d["size"] = [lamp.size, lamp.size_y if lamp.shape in ("RECTANGLE", "ELLIPSE") else lamp.size]
        self.link.put("light", uid(lamp), d)

    def _camera(self, o, scene):
        c = o.data
        r = scene.render
        w, h = r.resolution_x * r.pixel_aspect_x, r.resolution_y * r.pixel_aspect_y
        # how much the camera sees from top to bottom: at distance 1, or in metres when it has no perspective
        if c.sensor_fit == "VERTICAL":
            sensor, side = c.sensor_height, h
        else:
            sensor, side = c.sensor_width, (max(w, h) if c.sensor_fit == "AUTO" else w)
        tall = (c.ortho_scale if c.type == "ORTHO" else sensor / c.lens) * h / side
        self.link.put("camera", uid(c), {"name": c.name, "ortho": c.type == "ORTHO", "tall": tall, "wide": tall * w / h,
                                         "near": c.clip_start, "far": c.clip_end,
                                         "shift": [c.shift_x * side / w, c.shift_y * side / h]})

    def _scene(self, scene):
        world = scene.world
        sky = [0.05, 0.05, 0.05]
        if world is not None:
            sky = list(world.color)
            if world.node_tree is not None:
                out = world.node_tree.get_output_node("ALL")
                node = out.inputs["Surface"].links[0].from_node if out and out.inputs["Surface"].is_linked else None
                if node is not None and node.bl_idname == "ShaderNodeBackground":
                    sky = [c * node.inputs["Strength"].default_value for c in list(node.inputs["Color"].default_value)[:3]]
        self.link.put("scene", "scene", {
            "name": scene.name, "file": os.path.basename(bpy.data.filepath), "sky": sky,
            "rate": scene.render.fps / scene.render.fps_base, "frames": [scene.frame_start, scene.frame_end],
            "camera": uid(scene.camera), "unit": scene.unit_settings.scale_length,
            "look": scene.view_settings.view_transform, "props": custom_properties(scene)})
        sign = look.signature(scene)
        if sign != self.look_sign:
            self.look_sign = sign

            def job():
                colours = look.table(sign)
                if colours is None:
                    self.link.drop("look", "look")
                else:
                    self.link.put("look", "look", {"name": sign[1], "size": look.SIZE}, {"px": look.picture(colours).tobytes()})
            self.worker.add("look", job)

    def _selection(self, context):
        layer = context.view_layer
        self.link.put("scene", "selection", {"on": sorted(uid(o) for o in layer.objects if o.select_get(view_layer=layer)),
                                             "active": uid(layer.objects.active)})

    # -- clips -------------------------------------------------------------------------------------------------------
    def _refresh_clips(self):
        """Lists the actions each object can play: its own, those of its NLA strips, and for a rig every action that
        moves one of its bones."""
        wanted = collections.OrderedDict()

        def own_actions(owner):
            ad = owner.animation_data
            if ad is None:
                return []
            found = [ad.action] + [s.action for t in ad.nla_tracks for s in t.strips]
            return list(dict.fromkeys(a for a in found if a is not None))
        for i, o in self.objects.items():
            mine = own_actions(o)
            rig = o.type == "ARMATURE"
            for a in mine + ([a for a in bpy.data.actions if a not in mine] if rig else []):
                slot = animation.slot_for(a, o, "OBJECT")
                if slot is None:
                    continue
                curves = animation.channels(a, slot)
                if rig and any(b in o.data.bones for b in animation.bone_curves(curves)):
                    wanted["%d_%d" % (uid(a), i)] = (o, a, slot, "pose")
                if a in mine and animation.object_curves(curves):
                    wanted["%d_%d_o" % (uid(a), i)] = (o, a, slot, "object")
            if o.type == "MESH" and o.data.shape_keys is not None:
                key = o.data.shape_keys
                for a in own_actions(key):
                    slot = animation.slot_for(a, key, "KEY")
                    if slot is not None and animation.channels(a, slot):
                        wanted["%d_%d_k" % (uid(a), i)] = (o, a, slot, "shape")
        for key in set(self.link.keys("clip")) - set(wanted):
            self.link.drop("clip", key)
        self.dirty_clips = wanted

    def _clip(self, key, o, action, slot, kind, scene):
        """Generator: makes one clip, yielding now and then."""
        curves = animation.channels(action, slot)
        frames = animation.frame_list(action)
        d = {"name": action.name, "owner": uid(o), "kind": kind, "rate": scene.render.fps / scene.render.fps_base,
             "loop": bool(action.use_cyclic)}
        data = None
        if kind == "pose":
            sign, data = self.baked.get((uid(action), uid(o)), (None, None))
            if data is not None and data.shape[1] == len(o.data.bones) and sign == animation.signature(curves):
                d["baked"] = True
            else:
                if any(b.constraints for b in o.pose.bones):
                    d["plain"] = True      # made without the constraints
                for data in animation.pose_clip(o, curves, frames):
                    yield
        elif kind == "shape":
            data = animation.shape_clip(o.data.shape_keys, curves, frames)
        else:
            before = o.matrix_parent_inverse.copy() if o.parent is not None else Matrix()
            if o.parent is not None and o.parent_type == "BONE" and o.parent_bone in o.parent.data.bones:
                before = Matrix.Translation((0, o.parent.data.bones[o.parent_bone].length, 0)) @ before
            data = animation.object_clip(o, curves, frames, before)
        d["frames"] = len(data)
        d["size"] = int(data[0].size)
        self.link.put("clip", key, d, {"f": np.ascontiguousarray(data, np.float32).tobytes()})

    def bake(self, context, arm):
        """Makes exact clips of a rig's actions by playing them once, constraints and all."""
        scene = context.scene
        ad = arm.animation_data_create()
        old, old_slot, frame = ad.action, ad.action_slot, scene.frame_current
        self.guard = True
        made = 0
        try:
            inverse = np.linalg.inv(animation.rest_matrices(arm.data.bones))
            for a in bpy.data.actions:
                slot = animation.slot_for(a, arm, "OBJECT")
                if slot is None or not any(b in arm.data.bones for b in animation.bone_curves(animation.channels(a, slot))):
                    continue
                ad.action = a
                ad.action_slot = slot
                out = []
                for f in animation.frame_list(a):
                    scene.frame_set(f)
                    out.append(animation.pose(arm.evaluated_get(context.evaluated_depsgraph_get()), inverse))
                self.baked[(uid(a), uid(arm))] = (animation.signature(animation.channels(a, slot)), np.array(out, np.float32))
                made += 1
        finally:
            ad.action = old
            if old is not None and old_slot is not None:
                ad.action_slot = old_slot
            scene.frame_set(frame)
            self.guard = False
        self.clips_changed = self.moved = self.posed = True
        return made

    # -- from the games ----------------------------------------------------------------------------------------------
    def _messages(self, context):
        for _game, m in self.link.take_messages():
            kind = m.get("t")
            if kind == "select":
                layer = context.view_layer
                ids = m.get("ids")
                wanted = {w for w in ids if isinstance(w, (int, float))} if isinstance(ids, list) else set()
                active = None
                for o in layer.objects:
                    on = uid(o) in wanted
                    if m.get("add") and not on:
                        continue
                    if o.select_get(view_layer=layer) != on:
                        o.select_set(on, view_layer=layer)
                    if on:
                        active = o
                if active is not None:
                    layer.objects.active = active
                self.selection_changed = True
                if not bpy.app.background:
                    bpy.ops.ed.undo_push(message="Select from the game")
            elif kind == "joined":
                self.view = None
            elif kind == "send":
                for f in list(listeners):
                    try:
                        f(m.get("name"), m.get("value"))
                    except Exception:    # a script of the user's: it must not end the link
                        traceback.print_exc()

    # -- the 3D view -------------------------------------------------------------------------------------------------
    def _look_at_view(self):
        if bpy.app.background:
            return
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    space = area.spaces.active
                    r = space.region_3d
                    self.send_view(r.view_matrix.inverted_safe(), r.window_matrix, space.clip_start, space.clip_end)
                    return

    def send_view(self, place, projection, near, far):
        """Where Blender's 3D view looks from: place is its matrix in the world, projection its 4 x 4 projection."""
        ortho = abs(projection[3][3]) > 0.5
        v = axes.matrix(place) + (2.0 / projection[1][1], near, far)
        if self.view is not None and self.view[1] == ortho and max(abs(a - b) for a, b in zip(v, self.view[0])) < 1e-5:
            return
        self.view = (v, ortho)
        self.link.tell(struct.pack("<BBH15f", K_VIEW, 1 if ortho else 0, 0, *v))

    # -- the pump ----------------------------------------------------------------------------------------------------
    def _poll(self):
        """What Blender doesn't announce."""
        now = time.monotonic()
        self.scene_changed = self.selection_changed = True
        self._refresh_groups(bpy.context.scene)
        self.routine = set(self.objects)
        self.dirty_materials |= set(self.materials)
        for i, img in self.images.items():
            sign = self._image_signature(img)
            if i in self.image_sign and self.image_sign[i] != sign:
                self.dirty_images.add(i)
            elif img.is_dirty and now - self.image_seen.get(i, 0.0) > PAINT:
                self.image_seen[i] = now       # painted: look at the whole picture (an equal one isn't sent)
                self.dirty_images.add(i)
            self.image_sign[i] = sign

    def pump(self, budget=0.008, context=None):
        """One slice of work: call it often. Returns True when there is nothing left to do here."""
        context = context or bpy.context
        if not self.link.games and not self.link.items:
            return True              # nobody to send to: look at the file when the first game comes
        if self.guard or context.view_layer is None:
            return False
        start = time.perf_counter()
        try:
            return self._pump(context, start, budget)
        except ReferenceError:       # something was removed while we held it (undo, a script)
            self.reset()
            return False
        finally:
            spent = (time.perf_counter() - start) * 1000
            self.stats["pump_ms"] = max(self.stats["pump_ms"] * 0.98, spent)
            self.stats["worst_ms"] = max(self.stats["worst_ms"], spent)

    def _pump(self, context, start, budget):
        scene, layer = context.scene, context.view_layer

        def late():
            return time.perf_counter() - start > budget
        self._messages(context)
        now = time.monotonic()
        if self.fresh:               # after undo and opening a file, Blender hasn't worked out the objects' places yet
            context.view_layer.update()
            self.again = now + 0.5
        elif self.again and now > self.again:
            self.again = 0.0         # and once more when it has settled
            self.moved = self.posed = True
        if self.list_changed:
            self.list_changed = False
            self._refresh_list(context)
        elif not self.routine and now - self.last_poll > max(POLL, self.poll_cost * 20):
            began = time.perf_counter()
            self._poll()
            self.poll_cost = time.perf_counter() - began
            self.last_poll = time.monotonic()
        if self.dirty_data:
            data, self.dirty_data = self.dirty_data, set()
            for i, o in self.objects.items():
                if uid(o.data) in data:
                    self.dirty_objects.add(i)
                    if o.type == "ARMATURE":
                        self.dirty_rigs.add(i)
                        self.posed = self.clips_changed = True
                    elif o.type in MESH_TYPES:
                        self.dirty_meshes.setdefault(self.mesh_key.get(i, ""), now)
        self.dirty_meshes.pop("", None)
        if self.moved or self.moving:
            which = None if self.moved else self.moving
            self.moved, self.moving = False, set()
            self._matrices(context, which)
        if self.posed:
            self.posed = False
            self._poses(context)
        if self.scene_changed:
            self.scene_changed = False
            self._scene(scene)
        if self.selection_changed:
            self.selection_changed = False
            self._selection(context)
        # What is above looks at the whole scene. On a slow computer or in a big scene it can take the whole slice: the rest
        # always gets a part of its own, or it would never end
        start = max(start, time.perf_counter() - budget * 0.7)
        if self.dirty_objects:
            if len(self.dirty_objects) > self.objects_left:     # new ones since the last slice
                self._refresh_meshes()
                start = max(start, time.perf_counter() - budget * 0.7)
            self._some_objects(self.dirty_objects, layer, scene, late)
            if not self.dirty_objects:
                self._refresh_meshes()       # (one that changed again while it waited; may add it once more)
            self.objects_left = len(self.dirty_objects)
        self._look_at_view()
        while self.dirty_materials and not late():
            i = self.dirty_materials.pop()
            if i in self.materials:
                self._material(i, self.materials[i])
            if not self.dirty_materials:
                self._refresh_images()
        if not late():
            self._one_mesh(context)
        while self.dirty_images and not late():
            i = self.dirty_images.pop()
            if i in self.images:
                self._image(i, self.images[i])
        if self.clips_changed and not late():
            self.clips_changed = False
            self._refresh_clips()
            self.clip_job = None
        while not late() and (self.clip_job is not None or self.dirty_clips):
            if self.clip_job is None:
                key, (o, a, slot, kind) = self.dirty_clips.popitem(last=False)
                self.clip_job = self._clip(key, o, a, slot, kind, scene)
            if next(self.clip_job, self) is self:
                self.clip_job = None
        if self.routine and not late():
            self._some_objects(self.routine, layer, scene, late)
            if not self.routine:
                self._refresh_meshes()
        while self.worker.errors:
            self.warnings["GMBlender"] = [self.worker.errors.popleft()]
        return self.idle()

    def _some_objects(self, which, layer, scene, late):
        first = True
        while which and (first or not late()):
            first = False
            i = which.pop()
            o = self.objects.get(i)
            if o is not None:
                self._object(i, o, layer)
                if o.type == "LIGHT":
                    self._light(o)
                elif o.type == "CAMERA":
                    self._camera(o, scene)

    def idle(self):
        return not (self.list_changed or self.moved or self.moving or self.posed or self.dirty_objects or self.routine or self.dirty_meshes
                    or self.dirty_materials or self.dirty_images or self.dirty_clips or self.clip_job is not None
                    or self.worker.busy or self.clips_changed or self.dirty_data)

    def settle(self, context=None, seconds=30.0):
        """For scripts in a Blender without a window: works until every game has everything. Returns True when it has."""
        context = context or bpy.context
        end = time.monotonic() + seconds
        context.view_layer.update()
        self.last_poll = -1e9
        self.image_seen.clear()
        while time.monotonic() < end:
            if self.pump(0.05, context) and self.last_poll > 0 and self.link.up_to_date():
                return True
            time.sleep(0.005)
        return False

