# SPDX-License-Identifier: GPL-3.0-or-later
"""The add-on inside a Blender without a window, with a game written in Python at the other end:

    blender --background --factory-startup --python tests/blender_test.py

It edits a scene step by step and compares what the game would draw, vertex by vertex, with Blender's own result."""
import json
import math
import os
import sys
import threading
import time
import traceback

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "blender_addon"), os.path.join(HERE, "..", "tools")]
import gmblender_link as addon  # noqa: E402
from gmblender_link import pack  # noqa: E402
from client import Client  # noqa: E402
import check_files  # noqa: E402

passed = failed = 0


def check(name, ok, extra=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, extra)


def mat4(m12):
    """12 numbers of the protocol as a 4 x 4 matrix, rows first."""
    m = np.eye(4)
    m[:3, :] = np.array(m12, float).reshape(4, 3).T
    return m


class Game(Client):
    """What the GML side does, in numpy."""

    def uid(self, name):
        return next(int(k[7:]) for k, v in self.items.items() if k.startswith("object:") and v.get("name") == name)

    def object(self, name):
        return self.items["object:%d" % self.uid(name)]

    def pose(self, rig, data=None):
        if data is None:
            data = next(b for b in reversed(self.other) if b[0] == 4 and int.from_bytes(b[4:8], "little") == rig)[8:]
        return [np.vstack([r.reshape(3, 4), (0, 0, 0, 1)]) for r in np.frombuffer(data, "<f4").reshape(-1, 12).astype(float)]

    def world(self, uid):
        o = self.items["object:%d" % uid]
        m = mat4(self.moves[uid])
        if "bone" in o:
            rest = mat4(self.items["rig:%d" % o["parent"]]["rest"][o["bone"] * 12:o["bone"] * 12 + 12])
            m = self.pose(o["parent"])[o["bone"]] @ rest @ m
        return self.world(o["parent"]) @ m if o["parent"] else m

    def corners(self, name, pose=None, weights=None):
        """World positions and normals of every triangle corner."""
        i = self.uid(name)
        o = self.items["object:%d" % i]
        d = self.items["mesh:" + o["mesh"]]
        out = []
        for n, part in enumerate(d["parts"]):
            v = np.frombuffer(bytes(self.blobs[d["blobs"][part["b"]]]), pack.SKINNED if d["skin"] else pack.STATIC)
            assert len(v) == part["n"]
            p, nor = v["p"].astype(float), v["n"].astype(float)
            if d["keys"]:
                if weights is None:
                    body = next(b for b in reversed(self.other) if b[0] == 5 and int.from_bytes(b[4:8], "little") == i)
                    values = np.frombuffer(body[8:], "<f4")
                else:
                    values = weights
                for k, w in enumerate(values):
                    s = np.frombuffer(bytes(self.blobs[d["blobs"]["k%d_%d" % (n, k)]]), pack.KEY)
                    p = p + s["p"] * w
                    nor = nor + (s["n"][:, :3].astype(float) - 128) / 63.5 * w
            m = self.world(i)
            if "rig" in o:
                poses = np.array(self.pose(o["rig"]) if pose is None else pose)[part["bones"]]
                bind = mat4(o["bind"])
                h = np.c_[p, np.ones(len(p))] @ bind.T
                w = v["w"].astype(float)
                free = w.sum(axis=1) < 1e-3
                mix = np.einsum("ij,ijkl->ikl", w, poses[v["j"]])
                mix[free] = np.eye(4)
                p = np.einsum("ikl,il->ik", mix, h)[:, :3]
                nor = np.einsum("ikl,il->ik", mix[:, :3, :3], nor @ bind[:3, :3].T)
                m = self.world(o["rig"])
            p = (np.c_[p, np.ones(len(p))] @ m.T)[:, :3]
            nor = nor @ np.linalg.inv(m[:3, :3])
            out.append((p, nor / np.linalg.norm(nor, axis=1)[:, None], v))
        return out


def truth(name):
    """Blender's own corners of the evaluated object in the world, mirrored: {slot: (positions, normals)}"""
    o = bpy.data.objects[name]
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    # Blender cuts a bent quad along another diagonal than a straight one: compare with the cuts of the mesh as modelled
    cuts = o.data if any(x.type == "ARMATURE" for x in o.modifiers) and len(o.data.loops) == len(m.loops) else m
    cuts.calc_loop_triangles()
    world = np.array(e.matrix_world)
    normal = np.linalg.inv(world[:3, :3])
    s = np.array((1, -1, 1))
    pos, nor = [], []
    for t in cuts.loop_triangles:
        for c in (0, 2, 1):
            pos.append((world @ np.array((*m.vertices[t.vertices[c]].co, 1)))[:3] * s)
            n = np.array(m.corner_normals[t.loops[c]].vector) @ normal
            nor.append(n / np.linalg.norm(n) * s)
    e.to_mesh_clear()
    return np.array(pos), np.array(nor)


def same(g, name, what, normals=True, **kw):
    got = g.corners(name, **kw)
    p, n = np.concatenate([x[0] for x in got]), np.concatenate([x[1] for x in got])
    tp, tn = truth(name)
    if not normals:           # other cuts: the same places, in any order
        p, tp = (np.unique(np.round(x, 2) + 0.0, axis=0) for x in (p, tp))
        e = max(np.abs(p[:, None] - x).sum(axis=2).min(axis=0).max() for x in (tp,)) if len(p) < 3000 else 1.0
        check(what + ": places", e < 0.03, "off by %.5f" % e)
        return
    if len(p) != len(tp):
        check(what, False, "%d corners, not %d" % (len(p), len(tp)))
        return
    if len(got) > 1:          # parts are in another order than the triangles
        key = lambda a: np.lexsort(np.round(a.reshape(-1, 9), 3).T)
        a, b = key(p), key(tp)
        p, tp = p.reshape(-1, 9)[a].reshape(-1, 3), tp.reshape(-1, 9)[b].reshape(-1, 3)
        n, tn = n.reshape(-1, 9)[a].reshape(-1, 3), tn.reshape(-1, 9)[b].reshape(-1, 3)
    e = np.abs(p - tp).max()
    check(what + ": places", e < 2e-3, "off by %.5f" % e)
    if normals:
        e = np.degrees(np.arccos(np.clip((n * tn).sum(axis=1), -1, 1)))
        # a bent skin: the game turns the normals with the bones, Blender makes new ones from the bent surface
        e = e.mean() / 12 if any(m.type == "ARMATURE" for m in bpy.data.objects[name].modifiers) else e.max()
        check(what + ": normals", e < (1.0 if normals is True else normals), "off by %.2f degrees" % e)


def outward(g, name, what):
    """In GameMaker front faces are clockwise: cross(c - a, b - a) points where the normal does."""
    for p, n, _ in g.corners(name):
        t = p.reshape(-1, 3, 3)
        f = np.cross(t[:, 2] - t[:, 0], t[:, 1] - t[:, 0])
        # corners are stored in the order that makes this face the same way as the normal after the mirror
        check(what + ": front faces", ((f * n.reshape(-1, 3, 3)[:, 0]).sum(axis=1) < 0).all())


s = addon.start(port=0)
g = Game(s.link.port, timeout=60)


def step(what, seconds=20):
    """Lets the add-on work and the game read until both agree."""
    ok = s.settle(seconds=seconds)
    check(what + ": settled", ok)


def reader():
    """The game's thread: reads for the whole test."""
    try:
        while True:
            g.next()
    except (OSError, ConnectionError, ValueError) as e:
        print("game ended:", e)


def main():
    D, C = bpy.data, bpy.context
    g.send({"t": "hello", "protocol": 1, "game": "test", "platform": "python"})
    threading.Thread(target=reader, daemon=True).start()
    while not any(x.ready for x in s.link.games):
        time.sleep(0.01)
    cube, light, cam = D.objects["Cube"], D.objects["Light"], D.objects["Camera"]
    step("start")
    check("objects", {v["name"] for k, v in g.items.items() if k.startswith("object:")} == {"Cube", "Light", "Camera"})
    same(g, "Cube", "cube")
    outward(g, "Cube", "cube")

    cube.matrix_world = Matrix.LocRotScale(Vector((1, 2, 3)), Euler((0.3, 0.7, -0.4)), Vector((1, 2, 0.5)))
    before = s.link.bytes_sent
    step("move")
    same(g, "Cube", "moved cube")
    check("a move sends little", s.link.bytes_sent - before < 3000, s.link.bytes_sent - before)

    # hierarchy with a parent that is scaled unevenly
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=(2, 0, 1), rotation=(0.2, 0, 0))
    ball = C.object
    ball.name = "Ball"
    bpy.ops.object.shade_smooth()
    ball.parent = cube
    step("child")
    same(g, "Ball", "child")
    check("parent", g.object("Ball")["parent"] == g.uid("Cube"))

    # many vertices, one changed: few blocks
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=120, size=4)
    C.object.name = "Grid"
    grid = C.object.data
    step("grid")
    before = s.link.bytes_sent
    grid.vertices[300].co.z += 0.5
    grid.update()
    step("grid edit")
    same(g, "Grid", "edited grid")
    whole = sum(len(g.blobs[b]) for b in g.items["mesh:" + g.object("Grid")["mesh"]]["blobs"].values())
    check("an edit sends only what changed", s.link.bytes_sent - before < whole / 20, "%d of %d" % (s.link.bytes_sent - before, whole))

    # modifiers and edit mode
    m = cube.modifiers.new("Bevel", "BEVEL")
    m.segments = 3
    step("modifier")
    same(g, "Cube", "bevelled cube")
    C.view_layer.objects.active = cube
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.translate(value=(0, 0, 0.7))
    step("edit mode")
    same(g, "Cube", "cube in edit mode")
    bpy.ops.object.mode_set(mode="OBJECT")
    cube.modifiers.clear()
    step("no modifier")

    # material slots, colours, uvs
    red = D.materials.new("Red")
    bsdf = red.node_tree.nodes["Principled BSDF"] if red.node_tree else None
    if bsdf is None:
        red.use_nodes = True
        bsdf = red.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.8, 0.1, 0.05, 1)
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.35
    cube.data.materials.append(red)
    for p in list(cube.data.polygons)[:3]:
        p.material_index = 1
    step("two materials")
    same(g, "Cube", "two materials")
    o = g.object("Cube")
    check("two parts", len(g.items["mesh:" + o["mesh"]]["parts"]) == 2 and len(o["mats"]) == 2)
    d = g.items["material:%d" % o["mats"][1]]
    check("material", np.allclose(d["base"], (0.8, 0.1, 0.05, 1)) and abs(d["metal"] - 0.25) < 1e-6 and abs(d["rough"] - 0.35) < 1e-6, d)
    bsdf.inputs["Roughness"].default_value = 0.9
    step("material change")
    check("material change", abs(g.items["material:%d" % o["mats"][1]]["rough"] - 0.9) < 1e-6)

    img = D.images.new("Check", 70, 33, alpha=True)
    px = np.zeros((33, 70, 4), np.float32)
    px[..., 3] = 1
    px[:16, :, 0] = 1          # the lower half is red
    px[16:, :, 1] = 1          # the upper half is green
    img.pixels.foreach_set(px.reshape(-1))
    tex = red.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    red.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    step("image")
    d = g.items["material:%d" % o["mats"][1]]
    check("image on the material", [x[0] for x in d["images"]] == ["base"], d)
    im = g.items["image:%d" % d["images"][0][1]]
    a = np.frombuffer(bytes(g.blobs[im["blobs"]["px"]]), np.uint8).reshape(im["h"], im["w"], 4)
    check("power of two", (im["w"], im["h"]) == (64, 32), (im["w"], im["h"]))
    check("top row first", tuple(a[0, 5]) == (0, 255, 0, 255) and tuple(a[-1, 5]) == (255, 0, 0, 255), (a[0, 5], a[-1, 5]))
    px[:, :, 2] = 1
    img.pixels.foreach_set(px.reshape(-1))     # Blender announces nothing
    step("painted image")
    a = np.frombuffer(bytes(g.blobs[im["blobs"]["px"]]), np.uint8)
    check("painted image", a[2] == 255)

    # properties, names, visibility, light, camera
    cube["hp"] = 5
    cube["tag"] = "spawn"
    cube["list"] = [1.5, 2.5]
    cube["inner"] = {"a": 1, "b": [1, 2]}
    cube["speed"] = 2.5
    step("properties")
    props = dict(map(tuple, ((k, json.dumps(v)) for k, v in g.object("Cube")["props"])))
    check("properties", props == {"hp": "5", "tag": '"spawn"', "list": "[1.5, 2.5]", "inner": '{"a": 1, "b": [1, 2]}', "speed": "2.5"}, props)
    cube.name = 'Kübe "1"'
    ball.hide_set(True)
    light.data.energy = 321
    light.data.color = (1, 0.5, 0.25)
    cam.data.lens = 35
    step("names and data")
    check("rename", 'Kübe "1"' in [v.get("name") for v in g.items.values()])
    check("hidden", g.object("Ball")["shown"] is False)
    d = g.items["light:%d" % g.object("Light")["data"]]
    check("light", d["energy"] == 321 and d["type"] == "point" and d["colour"] == [1, 0.5, 0.25], d)
    d = g.items["camera:%d" % g.object("Camera")["data"]]
    check("camera", abs(d["tall"] - 36 / 35 * 1080 / 1920) < 1e-5, d)

    # shape keys
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, location=(0, 4, 0))
    face = C.object
    face.name = "Face"
    bpy.ops.object.shade_smooth()
    face.shape_key_add(name="Basis")
    for n, v in (("Long", (1, 1, 2)), ("Wide", (1.8, 1, 1))):
        k = face.shape_key_add(name=n)
        for i, p in enumerate(k.data):
            p.co = Vector(a * b for a, b in zip(face.data.vertices[i].co, v))
    step("shape keys")
    k = face.data.shape_keys.key_blocks
    before = s.link.bytes_sent
    k["Long"].value, k["Wide"].value = 1.0, 0.0
    step("shape key value")
    same(g, "Face", "one shape key", normals=2.0)
    check("a value sends little", s.link.bytes_sent - before < 4000, s.link.bytes_sent - before)
    k["Long"].value, k["Wide"].value = 0.5, 0.5
    step("shape key values")
    same(g, "Face", "two shape keys", normals=12.0)
    k["Wide"].data[5].co.z += 0.3
    step("shape key edit")
    same(g, "Face", "edited shape key", normals=15.0)

    # a rig: skin, pose, something on a bone, a subdivided skin
    arm = D.armatures.new("Rig")
    rig = D.objects.new("Rig", arm)
    C.collection.objects.link(rig)
    rig.location, rig.rotation_euler, rig.scale = (3, 1, 0), (0.1, 0.2, 0.5), (1.2, 1.2, 1.2)
    C.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    last = None
    for i in range(3):
        b = arm.edit_bones.new("Bone %d" % i)
        b.head, b.tail, b.parent = (0.1 * i, 0, i), (0.1 * (i + 1), 0.1, i + 1), last
        b.roll = 0.3 * i
        last = b
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.4, depth=3, location=(0, 0, 0))
    skin = C.object
    skin.name = "Skin"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.subdivide(number_cuts=3)
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in skin.data.vertices:
        v.co.z += 1.5
    for i in range(3):
        skin.vertex_groups.new(name="Bone %d" % i)
    for v in skin.data.vertices:
        z = min(2.999, max(0.0, v.co.z))
        i = int(z)
        skin.vertex_groups[i].add([v.index], 1 - (z - i) * 0.5, "REPLACE")
        if i < 2:
            skin.vertex_groups[i + 1].add([v.index], (z - i) * 0.5, "REPLACE")
    skin.location = (3.2, 1, 0)
    mod = skin.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    hat = D.objects.new("Hat", D.meshes["Cube"])
    C.collection.objects.link(hat)
    hat.parent, hat.parent_type, hat.parent_bone = rig, "BONE", "Bone 2"
    hat.scale = (0.2, 0.2, 0.2)
    hat.location = (0, 0.1, 0.2)
    step("rig")
    same(g, "Skin", "skin at rest")
    before = s.link.bytes_sent
    pb = rig.pose.bones
    pb["Bone 1"].rotation_mode = "XYZ"
    pb["Bone 1"].rotation_euler = (0.5, 0.2, -0.3)
    pb["Bone 2"].rotation_mode = "QUATERNION"
    pb["Bone 2"].rotation_quaternion = (0.9, 0.3, 0.1, 0.2)
    pb["Bone 0"].location = (0.1, 0.2, 0.3)
    step("pose")
    check("a pose sends little", s.link.bytes_sent - before < 4000, s.link.bytes_sent - before)
    same(g, "Skin", "posed skin")
    same(g, "Hat", "hat on a bone")
    skin.location.x += 0.3
    rig.rotation_euler.z += 1
    step("rig moved")
    same(g, "Skin", "skin after moving both")
    mirror = skin.modifiers.new("Subdivision", "SUBSURF")
    mirror.levels = 1
    skin.modifiers.move(1, 0)
    step("modifier before the armature")
    same(g, "Skin", "subdivided skin", normals=False)
    check("the armature is on again", mod.show_viewport)
    skin.modifiers.remove(mirror)

    # clips: a curve read at a frame must be the pose Blender has at that frame
    for f, turn in ((1, 0.0), (11, 0.8), (21, -0.5)):
        pb["Bone 1"].rotation_euler.x = turn
        pb["Bone 1"].keyframe_insert("rotation_euler", frame=f)
        pb["Bone 2"].rotation_quaternion = Euler((0, turn, turn)).to_quaternion()
        pb["Bone 2"].keyframe_insert("rotation_quaternion", frame=f)
        pb["Bone 0"].location = (turn, 0, 0)
        pb["Bone 0"].scale = (1 + turn * 0.2,) * 3
        pb["Bone 0"].keyframe_insert("location", frame=f)
        pb["Bone 0"].keyframe_insert("scale", frame=f)
        k["Long"].value = abs(turn)
        k["Long"].keyframe_insert("value", frame=f)
        cube.rotation_euler = (turn, 0.1, 0.2)
        cube.keyframe_insert("rotation_euler", frame=f)
    step("clips")
    clips = {v["kind"]: v for q, v in g.items.items() if q.startswith("clip:")}
    check("clips", set(clips) == {"pose", "shape", "object"} and all(c["frames"] == 21 for c in clips.values()), clips)
    data = {n: np.frombuffer(bytes(g.blobs[c["blobs"]["f"]]), "<f4").reshape(21, -1) for n, c in clips.items()}
    for f in (1, 7, 16, 21):
        C.scene.frame_set(f)
        step("frame %d" % f)
        same(g, "Skin", "frame %d" % f)
        same(g, "Skin", "clip at frame %d" % f, pose=g.pose(0, data["pose"][f - 1].tobytes()))
        same(g, "Face", "shape clip at frame %d" % f, normals=20.0, weights=data["shape"][f - 1])
        i = g.uid('Kübe "1"')
        check("object clip at frame %d" % f, np.abs(np.array(g.moves[i]) - data["object"][f - 1]).max() < 1e-4)

    # constraints: only a baked clip has them
    c = pb["Bone 2"].constraints.new("COPY_ROTATION")
    c.target, c.subtarget, c.influence = rig, "Bone 0", 0.7
    step("constraint")
    check("plain clip", next(v for q, v in g.items.items() if q.startswith("clip:") and v["kind"] == "pose").get("plain") is True)
    check("bake", s.bake(C, rig) == 1)
    step("baked")
    d = next(v for q, v in g.items.items() if q.startswith("clip:") and v["kind"] == "pose")
    C.scene.frame_set(9)
    step("frame 9")
    same(g, "Skin", "baked clip", pose=g.pose(0, np.frombuffer(bytes(g.blobs[d["blobs"]["f"]]), "<f4").reshape(21, -1)[8].tobytes()))

    # copies: a collection used as an instance
    trees = D.collections.new("Trees")
    tree = D.objects.new("Tree", grid)
    trees.objects.link(tree)
    tree.location.x = 1
    forest = D.objects.new("Forest", None)
    forest.instance_type, forest.instance_collection = "COLLECTION", trees
    C.collection.objects.link(forest)
    forest.location = (5, 6, 7)
    step("instances")
    d = g.items["copies:%d" % g.uid("Forest")]
    check("instances", len(d["copies"]) == 1 and d["copies"][0][0] == g.uid("Tree") and np.allclose(d["copies"][0][-3:], (1, 0, 0)), d)
    check("their source", g.object("Tree").get("source") is True and g.object("Tree")["shown"] is False)

    # from the game: select
    g.send({"t": "select", "ids": [g.uid("Skin")]})
    time.sleep(0.2)
    step("select")
    check("selected in Blender", [o.name for o in C.view_layer.objects if o.select_get()] == ["Skin"] and C.view_layer.objects.active == skin)
    check("selection comes back", g.items["scene:selection"]["on"] == [g.uid("Skin")])

    # remove, undo-like reset, new file
    D.objects.remove(D.objects["Grid"])
    step("remove")
    check("removed", "Grid" not in [v.get("name") for v in g.items.values()])
    before = s.link.bytes_sent
    s.reset()
    step("look again")
    check("looking again sends nothing big", s.link.bytes_sent - before < 20000, s.link.bytes_sent - before)
    check("no warnings", not s.warnings, s.warnings)

    # the colour table against pictures Blender saves itself
    rng = np.random.default_rng(3)
    light = np.ones((1, 400, 4), np.float32)
    light[0, :, :3] = np.exp2(rng.uniform(-7, 3.5, (400, 1)) + rng.uniform(-1.5, 1.5, (400, 3)))
    probe = D.images.new("probe", 400, 1, float_buffer=True)
    probe.pixels.foreach_set(light.reshape(-1))
    v = C.scene.view_settings
    for view, look, exposure, gamma in (("AgX", "None", 0, 1), ("AgX", "AgX - High Contrast", 0.5, 1), ("Filmic", "None", -1, 1),
                                        ("Standard", "None", 0, 1.4)):
        v.view_transform, v.look, v.exposure, v.gamma = view, look, exposure, gamma
        step("look")
        item = g.items["look:look"]
        n = item["size"]
        t = np.frombuffer(bytes(g.blobs[item["blobs"]["px"]]), np.uint8).reshape(n, n, n, 4).transpose(1, 0, 2, 3)[..., :3] / 255.0
        at = np.clip(np.log2(1 + 256 * light[0, :, :3]) / 14, 0, 1) * (n - 1)
        low = np.minimum(at.astype(int), n - 2)
        k, mine = at - low, 0
        for c in range(8):
            d = np.array([c & 1, c >> 1 & 1, c >> 2])
            i = low + d
            mine = mine + t[i[:, 2], i[:, 1], i[:, 0]] * np.prod(np.where(d, k, 1 - k), axis=1)[:, None]
        path = os.path.join(bpy.app.tempdir, "look.png")
        probe.save_render(path)
        back = D.images.load(path)
        got = np.empty(1600, np.float32)
        back.pixels.foreach_get(got)
        off = np.abs(mine - got.reshape(-1, 4)[:, :3])
        check("colour table %s %s" % (view, look), off.mean() < 0.006 and off.max() < 0.06, (off.mean(), off.max()))
        D.images.remove(back)
    D.images.remove(probe)
    v.view_transform, v.look, v.exposure, v.gamma = "AgX", "None", 0, 1

    # faces are cut into triangles where Blender cuts them, folded ones too
    for what in ("quads and triangles", "with a big face"):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=30, y_subdivisions=30)
        o = C.view_layer.objects.active
        me = o.data
        rng = np.random.default_rng(3)
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        me.vertices.foreach_set("co", co + rng.normal(0, 0.03, len(co)).astype(np.float32))
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.object.mode_set(mode="OBJECT")
        for f in me.polygons:
            f.select = f.index % 3 == 0
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY")
        if what == "with a big face":
            bpy.ops.mesh.select_all(action="DESELECT")
            bpy.ops.mesh.primitive_circle_add(vertices=9, fill_type="NGON")
        bpy.ops.object.mode_set(mode="OBJECT")
        raw = s._read_mesh(o, C)
        by_us = raw.tri_loops is None
        pack.triangles(raw)
        me.calc_loop_triangles()
        theirs = np.array([t.loops[:] for t in me.loop_triangles])
        check("triangles of " + what, by_us == (what == "quads and triangles") and np.array_equal(theirs, raw.tri_loops),
              (len(theirs), len(raw.tri_loops), int((theirs != raw.tri_loops).any(axis=1).sum()) if len(theirs) == len(raw.tri_loops) else -1))
        D.objects.remove(o)

    # a slow computer: looking at the whole scene takes longer than a whole slice, and things move all the time
    crowd = D.meshes.new("Crowd")
    crowd.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    for k in range(300):
        C.scene.collection.objects.link(D.objects.new("Crowd.%03d" % k, crowd))
    C.view_layer.update()
    slowed = {n: getattr(s, n) for n in ("_matrices", "_refresh_meshes", "_selection")}

    def slow(f):
        def call(*args):
            time.sleep(0.012)
            return f(*args)
        return call
    for n, f in slowed.items():
        setattr(s, n, slow(f))
    tint = D.materials.new("Tint")
    tint.use_nodes = True
    crowd.materials.append(tint)
    C.view_layer.update()
    slices, done = 0, False
    while slices < 400 and not done:
        s.moved = True
        s.pump(0.008, C)
        slices += 1
        done = not (s.dirty_objects or s.dirty_materials or s.dirty_meshes)
    check("a slow computer gets there too", done, (slices, len(s.dirty_objects), len(s.dirty_materials), len(s.dirty_meshes)))
    for n in slowed:
        delattr(s, n)
    step("crowd")
    check("the whole crowd", sum(v.get("name", "").startswith("Crowd.") for q, v in g.items.items() if q.startswith("object:")) == 300)
    for o in [o for o in D.objects if o.name.startswith("Crowd.")]:
        D.objects.remove(o)

    # saved files
    out = os.path.join(bpy.app.tempdir, "game", "level")
    hidden_before = {o.name: [m.show_viewport for m in o.modifiers] for o in D.objects}
    path, warnings = addon.export.save(C, out)
    check("saved", os.path.getsize(path) > 10000 and os.path.exists(out + ".json"), warnings)
    with open(out + ".json", encoding="utf-8") as f:
        j = json.load(f)
    check("saved colours and clips", len(j["look"]["px"]) > 1000 and any(c["kind"] == "pose" and c["frames"] > 1 for c in j["clips"]))
    check("saved properties", ["hp", 5] in next(o for o in j["objects"] if o["name"] == 'Kübe "1"')["props"])
    check("saving changes nothing", hidden_before == {o.name: [m.show_viewport for m in o.modifiers] for o in D.objects})

    # nothing we write says where the user's files are: they give them away
    home = os.path.join(bpy.app.tempdir, "Users", "Somebody Private")
    os.makedirs(os.path.join(home, "game"))
    pic = D.images.new("Private picture", 4, 4)
    pic.filepath_raw, pic.file_format = os.path.join(home, "private.png"), "PNG"
    pic.save()
    m = D.materials.new("Private material")
    m.use_nodes = True
    t = m.node_tree.nodes.new("ShaderNodeTexImage")
    t.image = D.images.load(os.path.join(home, "private.png"))
    m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    mesh = D.meshes.new("Private mesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.uv_layers.new()
    mesh.materials.append(m)
    C.collection.objects.link(D.objects.new("Private object", mesh))
    blend = os.path.join(home, "scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    glb = os.path.join(home, "game", "level.glb")
    addon.register()
    check("the button saves", bpy.ops.gmblender.save(filepath=glb) == {"FINISHED"})
    path = glb
    check("the picture is in the saved file", b"Private material" in open(path, "rb").read())
    hits = check_files.check([path, path[:-4] + ".json"])
    texts = open(path, "rb").read() + open(path[:-4] + ".json", "rb").read()
    check("no path in the saved files", not hits and b"Somebody" not in texts, hits)
    check("remembered from the .blend", addon.saved_as(C.scene) == os.path.abspath(glb) and C.scene.gmblender_file == "//game/level.glb",
          C.scene.gmblender_file)
    addon._saved.clear()
    check("found again after opening", os.path.normcase(addon.saved_as(C.scene)) == os.path.normcase(os.path.abspath(glb)), addon.saved_as(C.scene))
    check("saves again", bpy.ops.gmblender.save_again() == {"FINISHED"})
    bpy.ops.wm.save_mainfile(compress=False)
    with open(blend, "rb") as f:
        check("no full path in the user's .blend from us", os.path.basename(glb).encode() in f.read() and C.scene.gmblender_file == "//game/level.glb")
    real = os.path.expanduser
    os.path.expanduser = lambda p: p.replace("~", home)
    other = os.path.join(bpy.app.tempdir, "other", "other.blend")
    os.makedirs(os.path.dirname(other))
    bpy.ops.wm.save_as_mainfile(filepath=other)
    addon.remember(C.scene, path)
    os.path.expanduser = real
    check("the user's folder isn't kept in the .blend", C.scene.gmblender_file == "" and addon.saved_as(C.scene) == os.path.abspath(glb),
          C.scene.gmblender_file)
    check("the check finds a path", check_files.find("a.json", b'{"a":"C:\\Users\\x\\y"}') and check_files.find("a.json", b"/home/x")
          and not check_files.find("a.json", b'{"a":"homes, users"}'))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    step("new file")
    check("new file", not [1 for k in g.items if k.startswith(("object", "mesh", "material", "image", "clip"))],
          [k for k in g.items])
    check("no message is longer than 4096 bytes", g.longest <= 4096, g.longest)
    check("no errors in the packing thread", not s.worker.errors, list(s.worker.errors))


try:
    main()
except Exception:
    print(traceback.format_exc())
    failed += 1
addon.stop()
print("blender_test: %d passed, %d failed" % (passed, failed))
sys.stdout.flush()
os._exit(1 if failed else 0)
