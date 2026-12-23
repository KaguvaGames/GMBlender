# SPDX-License-Identifier: GPL-3.0-or-later
"""The whole chain: a Blender without a window edits a scene, a running GameMaker game says what it has and draws pictures
of it, and both are compared here with Blender's own values and renders.

    blender --background --factory-startup --python tests/scenario.py -- [port] [everywhere] [code]

Then start the demo with GMBLENDER_TEST=1 (GMBLENDER_HOST, GMBLENDER_PORT, GMBLENDER_CODE when it isn't on this computer).
GMBLENDER_ONLY=test_axes,test_back runs some steps only. GMBLENDER_WAIT: how long to wait for the game (300 s)."""
import base64
import math
import os
import sys
import time
import traceback

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bench  # noqa: E402
from bench import (C, CODE, D, EVERYWHERE, H, HERE, PORT, W, addon, ask, camera, check, clean, compare, from_op, game_picture,  # noqa: E402
                   heard, lamp, material, near, one, put, render, save, session, wait, world)

LEAN = os.environ.get("GMBLENDER_LEAN") == "1"      # phones and browsers: smaller loads


def sent_since(before):
    return addon.current.link.bytes_sent - before


def test_axes():
    """Letters and arrows that look wrong when one axis is turned or mirrored."""
    clean()
    red, green, blue = material("R", (0.7, 0.03, 0.03)), material("G", (0.03, 0.5, 0.03)), material("B", (0.03, 0.06, 0.7))
    for m, name, turn, place in ((red, "X", (0, math.pi / 2, 0), (1, 0, 0)), (green, "Y", (-math.pi / 2, 0, 0), (0, 1, 0)), (blue, "Z", (0, 0, 0), (0, 0, 1))):
        from_op(bpy.ops.mesh.primitive_cone_add, "Arrow " + name, m, radius1=0.22, depth=1.6, location=place, rotation=turn)
    t = D.curves.new("Text", "FONT")
    t.body, t.extrude, t.size = "FRONT", 0.06, 0.9
    t.materials.append(material("White", (0.8, 0.8, 0.8)))
    put("Text", t, (-1.6, -0.9, 0.1), (math.pi / 2, 0, 0))
    lamp("SUN", "Sun", 3, (4, -6, 8), (0, 0, 0))
    cam = camera((4.2, -6.5, 3.6), (0.1, 0, 0.5))
    text = [o for o in D.objects if o.type != "CAMERA"]
    got = ask(["names", ""], *[["object", o.name] for o in text], ["picture", W, H, ""])
    check("names", got[0] == sorted(o.name for o in D.objects), got[0])
    for o, v in zip(text, got[1:]):
        check("place of " + o.name, near(v["matrix"], world(o)), (v["matrix"], world(o)))
    compare("axes", got[-1])
    # a shifted lens, a tilted camera, no perspective
    cam.data.shift_x, cam.data.shift_y = 0.15, -0.1
    cam.rotation_euler.rotate_axis("Z", 0.3)
    C.view_layer.update()
    compare("shifted and tilted", one("picture", W, H, ""))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 6
    compare("no perspective", one("picture", W, H, ""))


def test_light():
    """Each lamp alone on the same objects, then the sky alone."""
    clean()
    grey, metal, shiny = material("Grey", (0.5, 0.5, 0.5), Roughness=0.9), material("Metal", (0.9, 0.6, 0.2), Metallic=1.0, Roughness=0.35), material("Shiny", (0.05, 0.2, 0.6), Roughness=0.25)
    from_op(bpy.ops.mesh.primitive_plane_add, "Floor", grey, size=12)
    for m, x in ((grey, -2.4), (metal, 0), (shiny, 2.4)):
        from_op(bpy.ops.mesh.primitive_uv_sphere_add, "Ball", m, True, segments=48, ring_count=24, radius=1, location=(x, 0, 1.05))
    camera((0, -8.5, 4.4), (0, 0, 0.6))
    sky = C.scene.world.node_tree.nodes["Background"].inputs[1]
    compare("sky only", one("picture", W, H, ""), 0.06, 0.1)       # Blender's has the soft shadows of the sky: the game has none
    sky.default_value = 0.0
    for kind, energy, place, more in (("SUN", 2.5, (3, -4, 6), dict(angle=0)), ("POINT", 900, (2, -3, 4), dict(shadow_soft_size=0)),
                                      ("SPOT", 1200, (-3, -4, 5), dict(shadow_soft_size=0, spot_size=0.7, spot_blend=0.3)),
                                      ("AREA", 500, (1, -5, 5), dict(size=0.3))):
        o = lamp(kind, kind, energy, place, (0, 0, 0.5), (1, 0.85, 0.7), **more)
        compare("light " + kind.lower(), one("picture", W, H, ""), 0.025, 0.035)
        D.objects.remove(o)
    for i in range(12):        # more lamps than the shader has: the strong ones count
        lamp("POINT", "L%d" % i, 60 if i < 8 else 0.5, (-3.5 + i, -2.5, 2.5), shadow_soft_size=0)
    compare("twelve lamps", one("picture", W, H, ""), 0.03, 0.03)


def without(name):
    """A render without an object: Cycles doesn't leave out the backs of surfaces."""
    D.objects[name].hide_render = True
    out = render()
    D.objects[name].hide_render = False
    return out


def test_materials():
    clean()
    n = 64
    y, x = np.mgrid[0:n, 0:n] / n
    img = D.images.new("Pattern", n, n, alpha=True)
    a = np.ones((n, n, 4), np.float32)
    a[..., 0], a[..., 1], a[..., 2] = x, y, (np.floor(x * 8) + np.floor(y * 8)) % 2
    a[..., 3] = np.hypot(x - 0.5, y - 0.5) < 0.4
    img.alpha_mode = "CHANNEL_PACKED"
    img.pixels.foreach_set(a.ravel())
    bump = D.images.new("Bumps", n, n)
    bump.colorspace_settings.name = "Non-Color"
    h = np.dstack([np.sin(x * 25.13) * -0.35, np.sin(y * 25.13) * -0.35, np.full((n, n), 0.87)])
    b = np.ones((n, n, 4), np.float32)
    b[..., :3] = h * 0.5 + 0.5
    bump.pixels.foreach_set(b.ravel())

    def textured(name, **links):
        m = material(name)
        t = m.node_tree
        i = t.nodes["Principled BSDF"].inputs
        for socket, (image, out) in links.items():
            tex = t.nodes.new("ShaderNodeTexImage")
            tex.image = image
            end = i[socket.replace("_", " ")]
            if socket == "Normal":
                nm = t.nodes.new("ShaderNodeNormalMap")
                t.links.new(tex.outputs["Color"], nm.inputs["Color"])
                t.links.new(nm.outputs["Normal"], end)
            else:
                t.links.new(tex.outputs[out], end)
        return m
    plain = textured("Pattern", Base_Color=(img, "Color"))
    bumpy = textured("Bumpy", Normal=(bump, "Color"))
    cut = textured("Cut", Base_Color=(img, "Color"), Alpha=(img, "Alpha"))
    turned = textured("Turned", Base_Color=(img, "Color"))
    mapping = turned.node_tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value, mapping.inputs["Rotation"].default_value = (0.1, 0.25, 0), (0, 0, 0.5)
    mapping.inputs["Scale"].default_value = (2, 1.5, 1)
    coord = turned.node_tree.nodes.new("ShaderNodeTexCoord")
    turned.node_tree.links.new(coord.outputs["UV"], mapping.inputs["Vector"])
    for t in turned.node_tree.nodes:
        if t.bl_idname == "ShaderNodeTexImage":
            turned.node_tree.links.new(mapping.outputs["Vector"], t.inputs["Vector"])
    glow = material("Glow", (0, 0, 0), Emission_Color=(1, 0.4, 0.1, 1), Emission_Strength=2.0, Specular_IOR_Level=0.0)
    glass = material("Glass", (0.1, 0.5, 0.9), Alpha=0.4)
    colours = material("Painted", (1, 1, 1))
    vc = colours.node_tree.nodes.new("ShaderNodeVertexColor")
    colours.node_tree.links.new(vc.outputs["Color"], colours.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    for i, m in enumerate((plain, bumpy, cut, turned, glow, glass, colours)):
        o = from_op(bpy.ops.mesh.primitive_plane_add, "Tile %d" % i, m, size=1.8, location=(-3 + (i % 4) * 2, 0, 3 - 2 * (i // 4)), rotation=(math.pi / 2, 0, 0))
        if m is colours:
            at = o.data.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
            at.data.foreach_set("color", [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 1, 1, 1, 1, 1])
    from_op(bpy.ops.mesh.primitive_plane_add, "Behind glass", plain, size=0.8, location=(1, 0.5, 1), rotation=(math.pi / 2, 0, 0))
    one_sided = material("One side", (0.8, 0.1, 0.1))
    one_sided.use_backface_culling = True
    from_op(bpy.ops.mesh.primitive_plane_add, "Away", one_sided, size=1.5, location=(3, 0, 1), rotation=(-math.pi / 2, 0, 0))
    lamp("SUN", "Sun", 2.5, (2, -6, 4))
    camera((0, -9, 2), (0, 0, 2), 33)
    compare("materials", one("picture", W, H, ""), 0.03, 0.03, without("Away"))
    got = ask(["material", "Glass"], ["material", "Cut"], ["material", "Bumpy"], ["material", "Nothing like it"])
    check("glass", got[0]["blend"] is True and near(got[0]["base"], (0.1, 0.5, 0.9, 0.4)), got[0])
    check("cut", got[1]["pictures"] == 1 and got[1]["mode"][3] == 1, got[1])
    check("normal map", got[2]["pictures"] == 1, got[2])
    check("a material that isn't there", got[3] == 0)
    # change a value, then paint
    b = glass.node_tree.nodes["Principled BSDF"].inputs
    b["Alpha"].default_value, b["Base Color"].default_value = 1.0, (0.8, 0.1, 0.1, 1)
    got = ask(["material", "Glass"], ["picture", W, H, ""])
    check("the glass became solid", got[0]["blend"] is False and near(got[0]["base"], (0.8, 0.1, 0.1, 1)), got[0])
    a[16:48, 16:48, :3] = (1, 0, 1)
    img.pixels.foreach_set(a.ravel())
    time.sleep(0.1)
    compare("painted", one("picture", W, H, ""), 0.03, 0.03, without("Away"))


def test_edits():
    """What people do all day: add, move, sculpt, parent, hide, rename, delete."""
    clean()
    blue, red = material("Blue", (0.05, 0.15, 0.7)), material("Red", (0.7, 0.05, 0.05))
    lamp("SUN", "Sun", 3, (3, -5, 7))
    camera((4, -9, 5), (0, 0, 0.5))
    cube = from_op(bpy.ops.mesh.primitive_cube_add, "Würfel ⬛", blue, size=1.5, location=(-1.5, 0, 0.75))
    cube.scale = (1, 0.5, 1.4)
    cube.data.materials.append(red)
    cube.data.polygons[2].material_index = cube.data.polygons[4].material_index = 1
    child = from_op(bpy.ops.mesh.primitive_monkey_add, "Monkey", red, True, size=1.2)
    child.parent, child.location, child.rotation_euler = cube, (1.8, 0.4, 0.2), (0.3, 0.2, 0.9)
    mirrored = from_op(bpy.ops.mesh.primitive_monkey_add, "Mirrored", blue, location=(2.4, 1.5, 0.6))
    mirrored.scale = (-1, 1, 1.5)
    blue.use_backface_culling = red.use_backface_culling = True
    C.view_layer.update()
    got = ask(["object", cube.name], ["object", "Monkey"], ["mesh", cube.name], ["object", "Mirrored"], ["object", "nobody"], ["picture", W, H, ""])
    check("unicode name and two materials", got[2] and got[2]["parts"] == 2 and got[2]["corners"] == 36, got[2])
    check("child", got[1]["parent"] == cube.name and near(got[1]["matrix"], world(child)), got[1])
    check("no such object", got[4] == 0)
    compare("added", got[5])
    before = addon.current.link.bytes_sent
    cube.location, cube.rotation_euler = (-1, 0.5, 1.2), (0.2, 0.1, 0.8)
    C.view_layer.update()
    got = ask(["object", cube.name], ["object", "Monkey"], ["picture", W, H, ""])
    check("moved with its child", near(got[0]["matrix"], world(cube)) and near(got[1]["matrix"], world(child)))
    check("a move is small", sent_since(before) < 6000, sent_since(before))
    compare("moved", got[2])
    # one vertex of a bigger mesh: only its piece travels
    grid = from_op(bpy.ops.mesh.primitive_grid_add, "Grid", red, True, x_subdivisions=120, y_subdivisions=120, size=6, location=(0, 0, -0.4))
    ask(["mesh", "Grid"])
    before = addon.current.link.bytes_sent
    grid.data.vertices[121 * 60 + 60].co.z = 1.5
    grid.data.update()
    got = ask(["object", "Grid"], ["picture", W, H, ""])
    sent = sent_since(before)
    check("sculpted", near(got[0]["box"][5], -0.4 + 1.5, 0.01), got[0]["box"])
    check("only the change travels", sent < (140000 if addon.current.link.games[0].piece_blocks > 1 else 60000), sent)      # browsers: 32 KB pieces
    print("one vertex of %d: %d bytes" % (len(grid.data.vertices), sent))
    compare("sculpted", got[1])
    # a modifier, a hidden object, another name, another parent
    m = grid.modifiers.new("Wave", "DISPLACE")
    m.strength = 0.3
    cube.hide_set(True)
    child.parent = None
    child.matrix_world = Matrix.Translation((2, -1, 1)) @ Euler((0, 0, 1)).to_matrix().to_4x4()
    mirrored.name = "Renamed"
    C.view_layer.update()
    got = ask(["object", cube.name], ["object", "Monkey"], ["object", "Mirrored"], ["object", "Renamed"], ["picture", W, H, ""])
    check("hidden", got[0]["shown"] is False and got[1]["shown"] is True)
    check("not a child any more", got[1]["parent"] == "" and near(got[1]["matrix"], world(child)))
    check("renamed", got[2] == 0 and got[3] != 0)
    cube.hide_render = True
    compare("hidden and displaced", got[4])
    # instances
    source = from_op(bpy.ops.mesh.primitive_cone_add, "Cone", blue, radius1=0.3, depth=0.8, location=(0, 0, 0.4))
    group = D.collections.new("Cones")
    group.objects.link(source)
    C.scene.collection.objects.unlink(source)
    for i in range(4):
        e = put("Stand %d" % i, None, (-3 + i * 2, -2.5, 0), (0, 0, i))
        e.instance_type, e.instance_collection = "COLLECTION", group
        e.scale = (1, 1, 1 + i * 0.4)
    got = ask(["object", "Stand 2"], ["picture", W, H, ""])
    check("a copy", got[0] and got[0]["copies"] == 1, got[0])
    compare("instances", got[1])
    D.objects.remove(child)
    D.objects.remove(grid)
    got = ask(["names", ""], ["object", "Monkey"], ["picture", W, H, ""])
    check("deleted", got[1] == 0 and "Grid" not in got[0], got[0])
    compare("deleted", got[2])


def test_data():
    """Custom properties, empties, boxes; what must not be mistaken for something else."""
    clean()
    camera((0, -10, 5), (0, 0, 0))
    for i in range(3):
        e = put("Spawn %d" % i, None, (i * 2, 1, 0.5), (0, 0, i * 0.5))
        e.empty_display_size = 0.5
        e["kind"], e["wave"] = "spawn", i
    box = from_op(bpy.ops.mesh.primitive_cube_add, "Wall", None, size=2, location=(0, 3, 1))
    text = 'Ünï "quoted" \\ \n line'
    box["solid"], box["speed"], box["layer"], box["x"] = True, 1.5, "top", -3
    box["list"], box["text"], box["empty"] = [1, 2, 3], text, ""
    box["more"] = {"a": 1, "health": {"max": 10}}
    C.scene["title"] = "Level 1"
    got = ask(["with", "kind", "spawn"], ["with", "wave"], ["with", "wave", 1], ["with", "solid", True], ["with", "solid", 1], ["with", "nothing"], ["with", "kind", "Spawn"],
              ["properties", "Wall"], ["property", "Wall", "speed"], ["property", "Wall", "layer"], ["property", "Wall", "x"], ["property", "Wall", "list"],
              ["property", "Wall", "text"], ["property", "Wall", "empty"], ["property", "Wall", "more"], ["property", "Wall", "missing"], ["property", "", "title"],
              ["object", "Wall"], ["object", "Spawn 1"], ["names", "empty"])
    spawns = ["Spawn 0", "Spawn 1", "Spawn 2"]
    check("objects with a property", got[0] == spawns and got[1] == spawns and got[2] == ["Spawn 1"], got[:3])
    check("with a value", got[3] == ["Wall"] and got[5] == [] and got[6] == [], got[3:7])
    check("property names", got[7] == ["empty", "layer", "list", "more", "solid", "speed", "text", "x"], got[7])
    check("values", got[8:14] == [1.5, "top", -3, [1, 2, 3], text, ""], got[8:14])
    check("a group of values", got[14] == {"a": 1, "health": {"max": 10}}, got[14])
    check("a missing one gives the default", got[15] == "(none)" and got[16] == "Level 1", got[15:17])
    check("box", near(got[17]["box"], (-1, -4, 0, 1, -2, 2)), got[17]["box"])
    turn = (got[18]["direction"] - (90 + math.degrees(0.5)) + 180) % 360 - 180
    check("an empty's box and direction", near(got[18]["box"], (1.5, -1.5, 0, 2.5, -0.5, 1), 0.3) and abs(turn) < 0.01, got[18])
    check("kinds", got[19] == spawns, got[19])
    # an edited property and a removed one are noticed although Blender announces neither
    box["speed"] = 2.5
    del box["solid"]
    got = ask(["property", "Wall", "speed"], ["property", "Wall", "solid"], ["with", "solid", True])
    check("edited properties", got == [2.5, "(none)", []], got)
    # nothing changed: nothing is sent, nothing is made again
    ask()
    addon.current.settle(C, 10)
    time.sleep(0.3)
    before = addon.current.link.bytes_sent
    end = time.monotonic() + 4
    while time.monotonic() < end:
        addon.current.pump(0.05)
        time.sleep(0.01)
    check("silence when nothing changes", sent_since(before) < 200, sent_since(before))
    ask()
    changed = bench.last.get("changes", {})
    check("nothing made again", not any(changed.get(k) for k in ("mesh", "object", "material", "image", "clip", "gone")), changed)


def skinned(name, bones=6, cuts=24):
    """A tube with bones along it."""
    arm = D.armatures.new(name + " Rig")
    rig = put(name + " Rig", arm, (0.3, 0.2, 0.1), (0, 0, 0.4), (1.2, 1.2, 1.2))
    C.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    up = None
    for i in range(bones):
        b = arm.edit_bones.new("b%d" % i)
        b.head, b.tail, b.parent = (0, 0, i * 3 / bones), (0, 0, (i + 1) * 3 / bones), up
        up = b
    bpy.ops.object.mode_set(mode="OBJECT")
    tube = from_op(bpy.ops.mesh.primitive_cylinder_add, name, material(name + " Skin", (0.7, 0.35, 0.1)), True, vertices=20, radius=0.35, depth=3, location=(0, 0, 0))
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(tube.data)
    for k in range(1, cuts):
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, -1.5 + 3 * k / cuts), plane_no=(0, 0, 1))
    bm.to_mesh(tube.data)
    bm.free()
    tube.location = (0, 0, 1.5)
    tube.parent = rig
    groups = [tube.vertex_groups.new(name="b%d" % i) for i in range(bones)]
    for v in tube.data.vertices:
        t = (v.co.z + 1.5) / 3 * bones - 0.5
        i = max(0, min(bones - 1, int(math.floor(t))))
        k = min(1, max(0, t - i))
        groups[i].add([v.index], 1 - k, "REPLACE")
        if i + 1 < bones and k > 0:
            groups[i + 1].add([v.index], k, "REPLACE")
    tube.modifiers.new("A", "ARMATURE").object = rig
    return rig, tube


def test_torn():
    """Messages that arrive in parts, or two at once, must give the same as whole ones."""
    clean()
    put("Here", None, (4, 5, 6))
    got = ask(["torn", "Here"], ["object", "Here"])
    check("torn and joined messages", got[0] == [1, 2, 2, 3, 0], got[0])
    check("what comes before its object waits for it", ask(["early"])[0] == [2, 7, 0, 0, 0])
    check("and nothing else has changed", near(got[1]["matrix"], world(D.objects["Here"])), got[1])


def test_bones():
    clean()
    lamp("SUN", "Sun", 3, (3, -5, 7))
    camera((3, -8, 4), (0, 0, 1.6))
    rig, tube = skinned("Tube")
    ball = from_op(bpy.ops.mesh.primitive_uv_sphere_add, "Ball", material("Red", (0.7, 0.03, 0.03)), True, radius=0.3)
    ball.parent, ball.parent_type, ball.parent_bone, ball.location = rig, "BONE", "b5", (0, 0.3, 0.1)
    for b in rig.pose.bones:
        b.rotation_mode = "XYZ"
        b.rotation_euler = (0.25, 0, 0.1)
    C.view_layer.update()
    got = ask(["object", "Ball"], ["mesh", "Tube"], ["picture", W, H, ""])
    check("on a bone", near(got[0]["matrix"], world(ball), 5e-3), (got[0]["matrix"], world(ball)))
    check("skinned", got[1]["skin"] is True)
    compare("bent", got[2])
    # the pose only: no vertices
    before = addon.current.link.bytes_sent
    rig.pose.bones["b2"].rotation_euler = (-0.9, 0, 0)
    C.view_layer.update()
    got = ask(["object", "Ball"], ["picture", W, H, ""])
    check("a pose is small", sent_since(before) < 8000, sent_since(before))
    check("the ball follows", near(got[0]["matrix"], world(ball), 5e-3))
    compare("bent again", got[1])
    # an animation: Blender plays it, then the game by itself
    ad = rig.animation_data_create()
    ad.action = D.actions.new("swing")
    for f, x in ((1, -0.4), (11, 0.4), (21, -0.4)):
        for b in rig.pose.bones:
            b.rotation_euler = (x, 0, 0)
            b.keyframe_insert("rotation_euler", frame=f)
    ball.animation_data_create().action = D.actions.new("hop")
    for f, x in ((1, 0.0), (21, 1.0)):
        ball.location.x = x
        ball.keyframe_insert("location", frame=f)
    C.scene.frame_set(8)
    got = ask(["clips", "Tube Rig"], ["clips", "Ball"], ["length", "Tube Rig", "swing"], ["object", "Ball"], ["play", "Tube Rig", "no such clip", 0], ["picture", W, H, ""])
    fps = C.scene.render.fps
    check("clips", got[0] == ["swing"] and got[1] == ["hop"] and near(got[2], 20 / fps), got[:3])
    check("no such clip", got[4] is False)
    compare("frame 8", got[5])
    truth = {}
    for f in (4, 15):
        C.scene.frame_set(f)
        truth[f] = (render(), world(ball))
    C.scene.frame_set(1)
    for f in (4, 15):
        got = ask(["play", "Tube Rig", "swing", (f - 1) / fps], ["play", "Ball", "hop", (f - 1) / fps], ["object", "Ball"], ["picture", W, H, ""], ["stop", "Tube Rig"], ["stop", "Ball"])
        check("plays frame %s" % f, got[0] and got[1] and near(got[2]["matrix"], truth[f][1], 2e-2), (got[2]["matrix"], truth[f][1]))
        compare("game plays %s" % f, got[3], truth=truth[f][0])
    got = ask(["play", "Tube Rig", "swing", 0, False], ["done", "Tube Rig", 0.1], ["done", "Tube Rig", 5], ["stop", "Tube Rig"], ["object", "Ball"], ["picture", W, H, ""])
    check("an animation ends", got[1] is False and got[2] is True, got[1:3])
    check("back to Blender's pose", near(got[4]["matrix"], world(ball), 5e-3))
    compare("back to frame 1", got[5])
    # more bones than the shader holds
    D.objects.remove(ball)
    D.objects.remove(tube)
    D.objects.remove(rig)
    rig, tube = skinned("Snake", 150, 100)
    for i, b in enumerate(rig.pose.bones):
        b.rotation_mode = "XYZ"
        b.rotation_euler = (0.03 * math.sin(i / 12), 0, 0.02)
    C.view_layer.update()
    got = ask(["mesh", "Snake"], ["picture", W, H, ""], ["pose", "Snake Rig"])
    link = addon.current.link
    blobs = next(i for i in link.items.values() if i.key == "mesh:o%d" % tube.session_uid).blobs
    for slot, bid in blobs.items():
        want, have = link.blob_data[bid].data, b""
        while len(have) < len(want):
            have += base64.b64decode(one("bytes", "Snake", slot, len(have), 600000))
        off = np.flatnonzero(np.frombuffer(have, np.uint8) != np.frombuffer(want, np.uint8)) if len(have) == len(want) else [-1]
        check("every byte of mesh part %s" % slot, len(off) == 0, (len(want), len(off), off[:12], off[-3:]))
    want = np.frombuffer(addon.current.link.items["pose:%d" % rig.session_uid].value[8:], "<f4")
    off = np.flatnonzero(np.abs(np.array(got[2]) - want) > 1e-3) if np.shape(got[2]) == want.shape else np.array([-1])
    check("every bone has its place", len(off) == 0, (len(off), off[:20] / 12))
    check("split by bones", got[0]["parts"] >= 3, got[0])
    compare("150 bones", got[1])


def test_shapes():
    clean()
    lamp("SUN", "Sun", 3, (3, -5, 7))
    camera((2, -6, 3), (0, 0, 0))
    o = from_op(bpy.ops.mesh.primitive_uv_sphere_add, "Face", material("Skin", (0.7, 0.4, 0.2)), True, segments=32, ring_count=16)
    o.shape_key_add(name="Basis")
    for k in range(7):
        s = o.shape_key_add(name="k%d" % k)
        d = Vector((math.cos(k), math.sin(k) * 0.5, math.sin(k * 2)))
        for i, v in enumerate(o.data.vertices):
            s.data[i].co = v.co * (1 + 0.8 * max(0, v.co.normalized().dot(d.normalized())) ** 3)
    blocks = o.data.shape_keys.key_blocks
    for b in blocks:
        b.value = 0
    got = ask(["mesh", "Face"], ["weights", "Face"], ["picture", W, H, ""])
    check("shape keys", got[0]["keys"] == 7 and got[1] == [0] * 7, got[:2])
    compare("no shape", got[2])
    for k, w in ((1, 1.0), (3, 0.5), (6, 0.7)):
        blocks["k%d" % k].value = w
    before = addon.current.link.bytes_sent
    C.view_layer.update()
    got = ask(["weights", "Face"], ["picture", W, H, ""])
    check("weights", near(got[0], (0, 1, 0, 0.5, 0, 0, 0.7)), got[0])
    check("a weight is small", sent_since(before) < 8000, sent_since(before))
    compare("three shapes", got[1])
    for k, w in ((1, 0.2), (2, 0.9), (4, 0.6), (3, 0)):
        blocks["k%d" % k].value = w
    C.view_layer.update()
    compare("four others", one("picture", W, H, ""))
    key = o.data.shape_keys
    for f, v in ((1, 0), (21, 1)):
        key.key_blocks["k5"].value = v
        key.key_blocks["k5"].keyframe_insert("value", frame=f)
    for k in (1, 2, 4, 6):
        key.key_blocks["k%d" % k].value = 0
    key.animation_data.action.name = "grow"
    C.scene.frame_set(1)
    got = ask(["clips", "Face"], ["play", "Face", "grow", 20 / C.scene.render.fps, False], ["weights", "Face"], ["picture", W, H, ""], ["stop", "Face"])
    check("shape clip", got[0] == ["grow"] and got[1] and near(got[2], (0, 0, 0, 0, 0, 1, 0)), got[:3])
    C.scene.frame_set(21)
    compare("grown", got[3])


def test_back():
    """From the game to Blender: what was clicked. And the 3D view's camera."""
    clean()
    cam = camera((0, -8, 4), (0, 0, 0.5))
    lamp("SUN", "Sun", 3, (3, -5, 7))
    a = from_op(bpy.ops.mesh.primitive_uv_sphere_add, "Left", None, True, location=(-2, 0, 1))
    b = from_op(bpy.ops.mesh.primitive_cube_add, "Right", None, location=(2, 0, 1), rotation=(0, 0, 0.5))
    g = material("Glass", (0.5, 0.5, 1), Alpha=0.3)
    from_op(bpy.ops.mesh.primitive_plane_add, "Pane", g, size=1, location=(2, -2, 1.4), rotation=(math.pi / 2, 0, 0))
    from bpy_extras.object_utils import world_to_camera_view
    deps = C.evaluated_depsgraph_get()
    points, want = [], []
    for p in ((-2, 0, 1), (2, 0, 1), (2.45, -2, 1.1), (0, 0, 3)):
        v = world_to_camera_view(C.scene, cam, Vector(p))
        points.append([v.x * W, (1 - v.y) * H])
    for x, y in points:
        x, y = (int(x) + 0.5) / W, (int(y) + 0.5) / H
        frame = [cam.matrix_world @ c for c in cam.data.view_frame(scene=C.scene)]       # top right, bottom right, bottom left, top left
        at = frame[3] + (frame[0] - frame[3]) * x + (frame[2] - frame[3]) * y
        eye = cam.matrix_world.translation
        hit, place, _, _, o, _ = C.scene.ray_cast(deps, eye, (at - eye).normalized())
        want.append([o.name, place.x, -place.y, place.z] if hit else 0)
    got = ask(["pick", W, H, *[[int(x), int(y)] for x, y in points]], ["screen", 2, 0, 1, W, H])
    for w, v in zip(want, got[0]):
        check("picked %s" % (w[0] if w else "nothing"), (w == 0 and v == 0) or (v and w and v[0] == w[0] and near(v[1:], w[1:], 0.03)), (v, w))
    check("to the screen", near(got[1], points[1], 0.01), (got[1], points[1]))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 9
    C.view_layer.update()
    v = world_to_camera_view(C.scene, cam, Vector((-2, 0, 1)))
    got = one("pick", W, H, [int(v.x * W), int((1 - v.y) * H)])
    check("picked without perspective", got[0] and got[0][0] == "Left" and abs(math.dist(got[0][1:], (-2, 0, 1)) - 1) < 0.04, got)
    cam.data.type = "PERSP"
    ask(["select", "Right"])
    check("selected in Blender", wait(lambda: b.select_get() and not a.select_get(), 5))
    check("and back in the game", one("selected") == ["Right"])
    ask(["select", "Left"])
    wait(lambda: a.select_get(), 5)
    check("another one", a.select_get() and not b.select_get() and C.view_layer.objects.active == a)
    # the 3D view: there is none without a window, so its numbers are given by hand
    place = Matrix.Translation((5, -7, 5)) @ (Vector((0, 0, 0.5)) - Vector((5, -7, 5))).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    cam.matrix_world = place
    cam.data.lens = 50
    C.view_layer.update()
    projection = cam.calc_matrix_camera(C.evaluated_depsgraph_get(), x=W, y=H)
    addon.current.send_view(place, projection, cam.data.clip_start, cam.data.clip_end)
    compare("Blender's view", one("picture", W, H, "view"))
    # what the game places stays there
    got = ask(["place", "Right", [1, 2, 3, 90]], ["object", "Right"])
    check("placed by the game", near(got[1]["matrix"][12:15], (1, 2, 3)))
    b.location = (0, 0, 5)
    C.view_layer.update()
    got = ask(["object", "Right"], ["place", "Right", 0], ["object", "Right"], ["show", "Left", 0], ["object", "Left"], ["show", "Left", 2], ["object", "Left"])
    check("Blender doesn't move it", near(got[0]["matrix"][12:15], (1, 2, 3)))
    check("given back", near(got[2]["matrix"], world(b)))
    check("shown and hidden by the game", got[4]["shown"] is False and got[6]["shown"] is True)


def test_looks():
    clean()
    camera((0, -5, 2), (0, 0, 0.5))
    lamp("SUN", "Sun", 6, (3, -5, 7))
    for i, c in enumerate(((0.8, 0.1, 0.1), (0.1, 0.8, 0.1), (0.1, 0.1, 0.8), (0.8, 0.8, 0.1), (0.9, 0.9, 0.9))):
        from_op(bpy.ops.mesh.primitive_uv_sphere_add, "B%d" % i, material("C%d" % i, c), True, radius=0.5, location=(i - 2, 0, 0.5))
    v = C.scene.view_settings
    for view, look, exposure in (("Standard", "None", 0), ("Filmic", "None", 0.5), ("AgX", "AgX - Punchy", 0)):
        v.view_transform, v.look, v.exposure = view, look, exposure
        compare("look " + view, one("picture", W, H, ""), 0.03, 0.04)
    v.view_transform, v.look, v.exposure = "AgX", "None", 0
    ask()


def test_island():
    """The sample scene, live and from its saved files."""
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "..", "samples", "island.blend"))
    begin = time.monotonic()
    got = ask(["names", "mesh"], ["picture", W, H, ""], ["clips", "Hero"], ["object", "Coin Model"], ["with", "kind", "coin"])
    print("island: %.2f s until the game had all of it" % (time.monotonic() - begin))
    check("island's objects", len(got[0]) == len([o for o in C.view_layer.objects if o.type == "MESH"]), len(got[0]))
    check("hero's clips", got[2] == ["idle", "walk", "wave"], got[2])
    check("hidden model", got[3] and got[3]["shown"] is False)
    check("ten coins", len(got[4]) == 10)
    compare("island", got[1], 0.05, 0.06)
    still = [["picture", W, H, ""], ["object", "House"], ["object", "Golden Ring"], ["object", "Camera"], ["object", "Sun"], ["object", "Hero Body"], ["with", "solid", True], ["property", "Hero", "speed"], ["property", "", "title"]]
    moving = []
    for clip, f in (("walk", 7), ("wave", 20)):
        moving += [["play", "Hero", clip, f / 24], ["picture", W, H, ""], ["object", "Hero Hat"], ["stop", "Hero"]]
    for f in (5, 13):
        moving += [["play", "Slime", "bounce", f / 24], ["play", "Sails", "spin", f / 24], ["picture", W, H, ""], ["weights", "Slime"], ["object", "Sails"], ["stop", "Slime"], ["stop", "Sails"]]
    # (a message from the game holds up to 1 MB: about three of these pictures)
    live = ask(*still) + ask(*moving[:8]) + ask(*moving[8:])
    got = []
    for q in (still, moving[:8], moving[8:]):
        part = ask(*q, what="file", file="island")
        check("the files load", part[0][0] is True, part[0])
        if part[0][0] is not True:
            return
        check("nothing left after clearing", all(v == 0 for v in part[-1].values()), part[-1])
        got += part[1:-1]

    def same(name, i, limit=0.012):
        x, y = game_picture(live[i]), game_picture(got[i])
        off, far = float(np.abs(x - y).mean()), float((np.abs(x - y).max(axis=2) > 0.15).mean())
        save("file " + name, x, y, np.clip(np.abs(x - y) * 6, 0, 1))
        print("file against live, %-12s average difference %.4f, clearly different %.4f" % (name, off, far))
        check("file picture " + name, off < limit and far < 0.006, (off, far))
    same("island", 0)
    for i, name in enumerate(("House", "Golden Ring", "Camera", "Sun", "Hero Body"), 1):
        check("file place of " + name, near(live[i]["matrix"], got[i]["matrix"]) and near(live[i]["box"], got[i]["box"], 5e-3), (live[i], got[i]))
    check("file properties", live[6:9] == got[6:9], got[6:9])
    at = 9
    for clip in ("walk", "wave"):
        same(clip, at + 1)
        check("file hat, " + clip, near(live[at + 2]["matrix"], got[at + 2]["matrix"], 6e-3), (live[at + 2]["matrix"], got[at + 2]["matrix"]))
        at += 4
    for f in (5, 13):
        same("frame %d" % f, at + 2)
        check("file weights %d" % f, near(live[at + 3], got[at + 3], 5e-3), (live[at + 3], got[at + 3]))
        check("file sails %d" % f, near(live[at + 4]["matrix"], got[at + 4]["matrix"], 6e-3), (live[at + 4]["matrix"], got[at + 4]["matrix"]))
        at += 7


def test_big():
    """Two big loads: one mesh of a million triangles, and three thousand objects. Neither side may stand still."""
    clean()
    lamp("SUN", "Sun", 3, (3, -5, 7))
    camera((0, -30, 18), (0, 0, 0))
    ask(["stats_reset"])
    n, many = (225, 800) if LEAN else (708, 3000)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1) * 30 - 15
    co = np.dstack([x, y, np.sin(x) * np.cos(y)]).reshape(-1, 3)
    i = np.arange((n - 1) * n).reshape(n - 1, n)[:, :-1].ravel()
    quads = np.stack([i, i + 1, i + n + 1, i + n], axis=1)
    me = D.meshes.new("Big")
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4))
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    me.update()
    put("Big", me)
    begin = time.monotonic()
    addon.current.stats["worst_ms"] = 0
    got = ask(["mesh", "Big"], ["stats"])
    spent, st = time.monotonic() - begin, addon.current.stats
    print("big mesh: %d triangles, %.1f MB, %.2f s; Blender's longest slice %.0f ms (read %.0f, packed beside it %.0f); the game's longest frame %.0f ms, building %.1f ms"
          % (got[0]["corners"] // 3, got[0]["corners"] * 52 / 1e6, spent, st["worst_ms"], st["read_ms"], st["pack_ms"], bench.last["slow"], got[1]["build"]))
    check("a big mesh", got[0]["corners"] == (n - 1) ** 2 * 6, got[0])
    D.objects.remove(D.objects["Big"])
    base = from_op(bpy.ops.mesh.primitive_ico_sphere_add, "Stone", material("Stone", (0.4, 0.4, 0.4)), subdivisions=2, radius=0.2)
    for k in range(many - 1):
        o = D.objects.new("Stone.%04d" % k, base.data)
        C.scene.collection.objects.link(o)
        o.location = ((k % 60) * 0.5 - 15, (k // 60) * 0.5 - 12, 0)
    C.view_layer.update()
    ask(["stats_reset"])
    begin = time.monotonic()
    addon.current.stats["worst_ms"] = 0
    got = ask(["names", "mesh"], ["stats"], ["picture", W, H, ""])
    print("%d objects: %.2f s; Blender's longest slice %.0f ms; the game's longest frame %.0f ms" % (many, time.monotonic() - begin, addon.current.stats["worst_ms"], bench.last["slow"]))
    check("many objects", len(got[0]) == many, len(got[0]))
    check("every one in its place", one("unplaced") == 0, (one("unplaced"), got[1]))
    print("messages that came in pieces:", got[1]["pieces"])
    compare("many objects", got[2], 0.03, 0.04)
    # move all of them, again and again: an animation
    stones = [o for o in D.objects if o.type == "MESH"]
    ask(["stats_reset"])
    slices, profile = [], None
    if os.environ.get("GMBLENDER_PROFILE"):
        import cProfile
        profile = cProfile.Profile()
    for f in range(30):
        for k, o in enumerate(stones):
            o.location.z = math.sin(f / 5 + k * 0.02)
        C.view_layer.update()
        t = time.perf_counter()
        if profile:
            profile.enable()
        addon.current.pump(0.008)
        if profile:
            profile.disable()
        slices.append((time.perf_counter() - t) * 1000)
        time.sleep(0.02)
    if profile:
        import pstats
        pstats.Stats(profile).sort_stats("tottime").print_stats(14)
    got = ask(["object", "Stone.0500"], ["stats"])
    print("%d moving: Blender %.1f ms each time; the game's longest frame %.0f ms, reading %.1f, building %.1f"
          % (many, sum(slices) / len(slices), bench.last["slow"], got[1]["take"], got[1]["build"]))
    check("they all moved", near(got[0]["matrix"], world(D.objects["Stone.0500"])))


def test_again():
    """Blender is closed and opened again: the game finds it by itself and has the same scene."""
    clean()
    from_op(bpy.ops.mesh.primitive_monkey_add, "Monkey", material("Red", (0.7, 0.05, 0.05)), True)
    lamp("SUN", "Sun", 3, (3, -5, 7))
    camera((2, -5, 2), (0, 0, 0))
    ask()
    old = addon.current
    if EVERYWHERE:
        said = " ".join(old.link.log)
        check("asked for the code, refused a wrong one", "refused (code)" in said and "refused (wrong_code)" in said and len(tokens) == 1, said)
    addon.stop()
    time.sleep(2)
    new = addon.start(PORT, EVERYWHERE, CODE, list(tokens), tokens.append)
    check("the port is free again", new is not None and new is not old)
    check("the game comes back", wait(lambda: any(g.ready for g in new.link.games), 20))
    got = ask(["names", ""], ["picture", W, H, ""])
    check("the same scene", got[0] == ["Cam", "Monkey", "Sun"], got[0])
    compare("after coming back", got[1])
    if EVERYWHERE:
        check("a paired device isn't asked again", "refused" not in " ".join(new.link.log) and len(tokens) == 1, list(new.link.log))


def end():
    """A new file: everything goes away, also in the game's memory."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    got = ask(["leaks"], ["names", ""], ["route"])
    check("a new file is empty", got[0]["objects"] == 0 and got[0]["meshes"] == 0 and got[0]["blobs"] <= 1 and got[0]["clips"] == 0 and got[0]["names"] == 0, got[0])
    check("cameras of GameMaker's own", abs(got[2][5] * got[2][0]) > 0, got[2])


STEPS = [test_axes, test_light, test_materials, test_edits, test_data, test_torn, test_bones, test_shapes, test_back, test_looks, test_island, test_big, test_again, end]
tokens = []       # devices paired during this run


def main():
    s = addon.start(PORT, EVERYWHERE, CODE, None, tokens.append)
    if s is None:
        print(addon.problem)
        check("the port is free", False)
        return
    session.listeners.append(heard)
    print("waiting for the game on port", s.link.port, flush=True)
    if not wait(lambda: any(g.ready for g in s.link.games), float(os.environ.get("GMBLENDER_WAIT", "300"))):
        check("the game connects", False)
        return
    print("connected:", [(g.name, g.platform) for g in s.link.games], flush=True)
    only = os.environ.get("GMBLENDER_ONLY", "")
    for f in STEPS:
        if only and f.__name__ not in only.split(","):
            continue
        begin, before = time.monotonic(), bench.failed
        try:
            f()
        except Exception:
            print(traceback.format_exc(), flush=True)
            check(f.__name__, False, "stopped")
            if not wait(lambda: any(g.ready for g in addon.current.link.games), 15):
                print("the game has gone")
                break
        print("%-18s %5.1f s  %s" % (f.__name__, time.monotonic() - begin, "ok" if bench.failed == before else "FAILED"), flush=True)
    check("no warnings of the packing thread", not addon.current.worker.errors, list(addon.current.worker.errors))
    try:
        ask(what="end")
    except RuntimeError:
        pass


try:
    main()
except Exception:
    print(traceback.format_exc())
    bench.failed += 1
addon.stop()
print("scenario: %d passed, %d failed" % (bench.passed, bench.failed), flush=True)
os._exit(1 if bench.failed else 0)
