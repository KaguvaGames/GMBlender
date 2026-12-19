# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Saves the scene as files a finished game loads without Blender:

  <name>.glb    meshes, materials, images, rigs, animations: Blender's own glTF exporter writes it, GMglTF reads it
  <name>.json   what glTF has no place for, or keeps differently: custom properties, lights as Blender has them, cameras,
                the sky, hidden objects, rigid bodies. The same descriptions as the live link (docs/PROTOCOL.md).
"""
import base64
import json
import os
import zlib

import bpy
import numpy as np

from . import animation, look
from .session import Session


class _Collector:
    """Stands in for the link: keeps the items instead of sending them."""

    def __init__(self):
        self.items = {}
        self.games = ()

    def put(self, kind, key, value, blobs=None):
        self.items["%s:%s" % (kind, key)] = value
        return True

    def put_many(self, kind, values):
        for key, value in values.items():
            self.put(kind, key, value)

    def drop(self, kind, key):
        self.items.pop("%s:%s" % (kind, key), None)

    def add(self, key, job):
        """The worker's part: pictures aren't needed here."""

    def keys(self, kind):
        return [k.split(":", 1)[1] for k in self.items if k.startswith(kind + ":")]


def describe(context):
    """The scene without its meshes, pictures and clips."""
    s = Session.__new__(Session)
    s.link = s.worker = _Collector()
    s.guard, s.warnings, s.baked, s.view, s.image_limit = False, {}, {}, None, 2048
    s.reset()
    s._refresh_list(context)
    s._matrices(context)
    s._scene(context.scene)
    for i, o in s.objects.items():
        s._object(i, o, context.view_layer)
        if o.type == "LIGHT":
            s._light(o)
        elif o.type == "CAMERA":
            s._camera(o, context.scene)
    for i, m in s.materials.items():
        s._material(i, m)
    return s


def save(context, path, animations=True):
    """Writes both files. path may end in .glb or not. Returns (glb path, [warnings])."""
    base = os.path.splitext(bpy.path.abspath(path))[0] if path.lower().endswith((".glb", ".json")) else bpy.path.abspath(path)
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
    context.view_layer.update()
    s = describe(context)
    items = s.link.items
    objects = s.objects
    warnings = ["%s: %s" % (k, "; ".join(v)) for k, v in s.warnings.items()]

    # The exporter can apply modifiers or write shape keys, not both. Modifiers of the meshes without shape keys are
    # applied here, on a copy that is thrown away afterwards; an armature stays a modifier (it becomes a glTF skin).
    swapped, hidden = [], []
    depsgraph = context.evaluated_depsgraph_get()
    try:
        for o in objects.values():
            if o.type != "MESH" or o.data.shape_keys is not None:
                continue
            arm = s.armature_of(o)
            active = [m for m in o.modifiers if m.show_viewport and m != arm]
            if not active:
                continue
            if arm is not None:
                arm.show_viewport = False
                depsgraph = context.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(o.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph)
            if arm is not None:
                arm.show_viewport = True
            hidden += [(m, m.show_viewport) for m in active]
            swapped.append((o, o.data, mesh))
        for m, _ in hidden:
            m.show_viewport = False
        for o, _, mesh in swapped:
            mesh.name = o.data.name
            o.data = mesh
        bpy.ops.export_scene.gltf(
            filepath=base + ".glb", export_format="GLB", use_active_scene=True, use_visible=False, export_yup=True,
            export_apply=False, export_texcoords=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
            export_vertex_color="ACTIVE", export_all_vertex_colors=False, export_active_vertex_color_when_no_material=True,
            export_cameras=True, export_lights=True, export_extras=False, export_skins=True, export_def_bones=False,
            export_morph=True, export_morph_normal=True, export_animations=animations, export_animation_mode="ACTIONS",
            export_force_sampling=True, export_optimize_animation_size=True, export_image_format="AUTO", check_existing=False)
    finally:
        for o, data, mesh in swapped:
            o.data = data
            bpy.data.meshes.remove(mesh)
        for m, on in hidden:
            m.show_viewport = on
        context.view_layer.update()

    out = {"gmblender": 1, "blender": bpy.app.version_string, "scene": items["scene:scene"], "objects": [], "lights": {},
           "cameras": {}, "materials": {}}
    names = {i: o.name for i, o in objects.items()}
    for key, v in items.items():
        kind, i = key.split(":", 1)
        if kind == "object":
            if "copies" in v:
                continue                  # the exporter writes copies as objects of their own
            v = dict(v)
            v["parent"] = names.get(v.get("parent"), "")
            if "rig" in v:
                v["rig"] = names.get(v["rig"], "")
            v["mats"] = [m.material.name if m.material else "" for m in objects[int(i)].material_slots]
            o = objects[int(i)]
            if o.type == "ARMATURE" and len(o.data.bones):
                v["bones"] = animation.rig(o)
                s.inverse_rest[int(i)] = np.linalg.inv(animation.rest_matrices(o.data.bones))
                now = animation.pose(o.evaluated_get(context.evaluated_depsgraph_get()), s.inverse_rest[int(i)])
                v["pose"] = [round(float(x), 6) for x in now.reshape(-1)]
            if o.type == "MESH" and o.data.shape_keys is not None:
                v["weights"] = [0.0 if b.mute else round(b.value, 6) for b in o.data.shape_keys.key_blocks][1:]
            v["place"] = [round(x, 6) for x in s.last_move[int(i)]]
            for k in ("mesh", "bind"):
                v.pop(k, None)
            out["objects"].append(v)
        elif kind in ("light", "camera"):
            out[kind + "s"][i] = v
        elif kind == "material":
            v = dict(v)
            v.pop("images", None)
            out["materials"][v["name"]] = v
    cam = out["scene"].get("camera")
    out["scene"] = dict(out["scene"], camera=names.get(cam, ""))
    colours = look.table(look.signature(context.scene))
    if colours is not None:
        out["look"] = {"size": look.SIZE, "px": base64.b64encode(zlib.compress(look.picture(colours).tobytes(), 9)).decode("ascii")}
    out["clips"] = _clips(s, context.scene) if animations else []
    with open(base + ".json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return base + ".glb", warnings


def _clips(s, scene):
    """What the live link calls clips: which object plays which animation of the .glb, and its frames."""
    out = []
    s._refresh_clips()
    for o, action, slot, kind in s.dirty_clips.values():
        frames = animation.frame_list(action)
        out.append({"name": action.name, "owner": o.name, "kind": kind, "first": frames[0], "frames": len(frames),
                    "rate": scene.render.fps / scene.render.fps_base, "loop": bool(action.use_cyclic)})
    return out
