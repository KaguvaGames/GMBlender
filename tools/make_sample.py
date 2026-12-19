# SPDX-License-Identifier: MIT
"""Makes the demo's scene, "Windmill Island", from nothing: no downloaded models or pictures.

    blender --background --factory-startup --python tools/make_sample.py -- <repository>

Writes samples/island.blend and, with the add-on's own "Save for the game", datafiles/island.glb + island.json."""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise

ROOT = sys.argv[sys.argv.index("--") + 1]
sys.path[:0] = [os.path.join(ROOT, "blender_addon"), os.path.join(ROOT, "tools")]
D, C = bpy.data, bpy.context
random.seed(7)


# -- helpers ---------------------------------------------------------------------------------------------------------
def material(name, colour, rough=0.8, metal=0.0, glow=None, strength=1.0, alpha=1.0, two=False):
    m = D.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Base Color"].default_value = (*colour, 1)
    b["Roughness"].default_value, b["Metallic"].default_value, b["Alpha"].default_value = rough, metal, alpha
    if glow:
        b["Emission Color"].default_value, b["Emission Strength"].default_value = (*glow, 1), strength
    m.use_backface_culling = not two
    m.diffuse_color = (*colour, alpha)
    return m


def node(m, kind, **values):
    n = m.node_tree.nodes.new(kind)
    for k, v in values.items():
        setattr(n, k, v)
    return n


def picture(name, rgb, data=False):
    h, w = rgb.shape[:2]
    img = D.images.new(name, w, h)
    if data:
        img.colorspace_settings.name = "Non-Color"
    a = np.ones((h, w, 4), np.float32)
    a[..., :3] = rgb[::-1]
    img.pixels.foreach_set(a.ravel())
    img.pack()
    return img


def collection(name):
    c = D.collections.new(name)
    C.scene.collection.children.link(c)
    return c


def add(name, data, where, place=(0, 0, 0), turn=(0, 0, 0), size=(1, 1, 1), parent=None, **props):
    o = D.objects.new(name, data)
    where.objects.link(o)
    o.location, o.rotation_euler = place, turn
    o.scale = (size,) * 3 if isinstance(size, (int, float)) else size
    o.parent = parent
    for k, v in props.items():
        o[k] = v
    return o


class Shape:
    """Collects boxes, cones and balls into one mesh."""

    def __init__(self):
        self.v, self.f, self.m, self.s, self.uv = [], [], [], [], []

    def _face(self, ids, mat, smooth, uv):
        self.f.append(ids)
        self.m.append(mat)
        self.s.append(smooth)
        self.uv += uv

    def box(self, centre, size, mat=0, taper=1.0, turn=None, uv=1.0):
        n, t = len(self.v), turn or Matrix()
        for x, y, z in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
            k = taper if z > 0 else 1.0
            self.v.append(Vector(centre) + t @ Vector((x * size[0] / 2 * k, y * size[1] / 2 * k, z * size[2] / 2)))
        for ids, a, b in (((0, 3, 2, 1), 0, 1), ((4, 5, 6, 7), 0, 1), ((0, 1, 5, 4), 0, 2), ((1, 2, 6, 5), 1, 2), ((2, 3, 7, 6), 0, 2), ((3, 0, 4, 7), 1, 2)):
            w, h = size[a] * uv, size[b] * uv
            self._face([n + i for i in ids], mat, False, [(0, 0), (w, 0), (w, h), (0, h)])
        return self

    def lathe(self, profile, sides=12, centre=(0, 0, 0), mat=0, smooth=True, squash=1.0):
        """profile: [(radius, height), ...] from the bottom up."""
        n = len(self.v)
        for r, z in profile:
            for i in range(sides):
                a = 2 * math.pi * i / sides
                self.v.append(Vector(centre) + Vector((r * math.cos(a), r * math.sin(a) * squash, z)))
        for k in range(len(profile) - 1):
            for i in range(sides):
                j, u = (i + 1) % sides, i / sides
                self._face([n + k * sides + i, n + k * sides + j, n + (k + 1) * sides + j, n + (k + 1) * sides + i], mat, smooth,
                           [(u * 3, k / 2), ((i + 1) / sides * 3, k / 2), ((i + 1) / sides * 3, (k + 1) / 2), (u * 3, (k + 1) / 2)])
        for k, flip in ((0, True), (len(profile) - 1, False)):
            if profile[k][0] > 1e-4:
                ids = [n + k * sides + i for i in range(sides)]
                self._face(ids[::-1] if flip else ids, mat, False, [(0.5, 0.5)] * sides)
        return self

    def ball(self, centre, r, mat=0, sides=16, rings=9, squash=1.0):
        return self.lathe([(max(1e-5, r * math.sin(math.pi * k / rings)), -r * math.cos(math.pi * k / rings)) for k in range(rings + 1)],
                          sides, centre, mat, True, squash)

    def mesh(self, name, *mats):
        me = D.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.float32(self.uv).ravel())
        me.polygons.foreach_set("material_index", self.m)
        me.polygons.foreach_set("use_smooth", self.s)
        for m in mats:
            me.materials.append(m)
        me.validate()
        me.update()
        return me


def key(target, path, frame, value, index=-1):
    if index < 0:
        setattr(target, path, value)
    target.keyframe_insert(path, index=index, frame=frame)


def set_linear(action):
    from bpy_extras import anim_utils
    for slot in action.slots:
        for c in anim_utils.action_get_channelbag_for_slot(action, slot).fcurves:
            for p in c.keyframe_points:
                p.interpolation = "LINEAR"


# -- the ground ------------------------------------------------------------------------------------------------------
def height(x, y):
    r = math.hypot(x, y * 1.15)
    n = noise.noise(Vector((x * 0.11, y * 0.11, 3.7)))
    edge = 15.5 + 2.2 * noise.noise(Vector((x * 0.09 + 9, y * 0.09, 0)))
    beach = min(1.0, max(-1.2, (edge - r) / 2.6))
    hill = 2.4 * math.exp(-((x + 7.5) ** 2 + (y - 6.5) ** 2) / 22)
    flat = min(1.0, math.hypot(x - 3.5, y + 1) / 6.5)
    return beach * 0.9 - 0.35 + (hill + 0.55 * n * flat) * max(0.0, beach)


def ground(where):
    n, side = 96, 44.0
    v = [(x * side / n - side / 2, y * side / n - side / 2, 0) for y in range(n + 1) for x in range(n + 1)]
    v = [(x, y, height(x, y)) for x, y, _ in v]
    f = [(y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x) for y in range(n) for x in range(n)]
    me = D.meshes.new("Ground")
    me.from_pydata(v, [], f)
    me.polygons.foreach_set("use_smooth", [True] * len(f))
    colour = me.color_attributes.new("Colour", "FLOAT_COLOR", "POINT")
    out = []
    for x, y, z in v:
        k = min(1.0, max(0.0, (z - 0.32) / 0.22))
        spot = 0.5 + 0.5 * noise.noise(Vector((x * 0.5, y * 0.5, 1)))
        path = max(0.0, 1 - abs(math.hypot(x - 3.5, y + 1) - 6.2) / 0.8) * k
        grass = np.array((0.09, 0.27, 0.045)) * (0.75 + 0.5 * spot)
        sand = np.array((0.62, 0.47, 0.27)) * (0.9 + 0.15 * spot)
        c = sand * (1 - k) + grass * k
        c = c * (1 - 0.8 * path) + np.array((0.42, 0.30, 0.17)) * 0.8 * path
        out += [*c, 1.0]
    colour.data.foreach_set("color", out)
    m = material("Ground", (1, 1, 1), 0.95)
    n = node(m, "ShaderNodeVertexColor", layer_name="Colour")
    m.node_tree.links.new(n.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    me.materials.append(m)
    return add("Ground", me, where, solid=False)


def bricks():
    """Colour, normal map and roughness of a brick wall, calculated."""
    n = 256
    y, x = np.mgrid[0:n, 0:n] / n
    row = np.floor(y * 8)
    u = (x * 4 + 0.5 * (row % 2)) % 1
    v = (y * 8) % 1
    edge = np.minimum(np.minimum(u, 1 - u) * 2, np.minimum(v, 1 - v))
    high = np.clip(edge / 0.12, 0, 1)
    rng = np.random.default_rng(5)
    which = (np.floor(x * 4 + 0.5 * (row % 2)) % 4 + row * 4).astype(int)
    shade = rng.uniform(0.75, 1.15, 64)[which] * (1 + rng.normal(0, 0.03, (n, n)))
    k = high[..., None]
    rgb = np.clip((np.array((0.78, 0.40, 0.28)) * shade[..., None]) * k + np.array((0.78, 0.74, 0.68)) * (1 - k), 0, 1)
    dx = (np.roll(high, -1, 1) - np.roll(high, 1, 1)) * 2.2
    dy = (np.roll(high, -1, 0) - np.roll(high, 1, 0)) * 2.2
    nor = np.dstack([-dx, dy, np.ones_like(dx)])
    nor /= np.linalg.norm(nor, axis=2)[..., None]
    rough = np.repeat((0.95 - 0.35 * high)[..., None], 3, axis=2)
    return picture("bricks", rgb), picture("bricks normal", nor * 0.5 + 0.5, True), picture("bricks roughness", rough, True)


def build():
    world, play, lights = collection("World"), collection("Gameplay"), collection("Lights")
    ground(world)
    water = material("Water", (0.02, 0.19, 0.26), 0.12, alpha=0.72)
    add("Water", Shape().box((0, 0, 0), (90, 90, 0.02)).mesh("Water", water), world, (0, 0, 0.02))

    # -- trees and rocks: many objects, few meshes
    bark, leaves = material("Bark", (0.16, 0.085, 0.045), 0.95), material("Leaves", (0.045, 0.20, 0.05), 0.85)
    pine = Shape().lathe([(0.2, -0.3), (0.15, 0.9)], 9, mat=0)
    for k in range(3):
        pine.lathe([(0.05, 0.55 + k * 0.62), (1.0 - k * 0.24, 0.7 + k * 0.62), (0.02, 1.75 + k * 0.66)], 11, mat=1, smooth=False)
    pine = pine.mesh("Pine", bark, leaves)
    stone = material("Stone", (0.30, 0.31, 0.33), 0.9)
    rock = Shape().ball((0, 0, 0), 0.5, 0, 9, 6)
    for v in rock.v:
        v *= 1 + 0.35 * noise.noise(v * 2.3)
    rock.s = [False] * len(rock.s)
    rock = rock.mesh("Rock", stone)
    made = 0
    for _ in range(400):
        x, y = random.uniform(-16, 16), random.uniform(-15, 15)
        z = height(x, y)
        if z < 0.5 or math.hypot(x - 3.5, y + 1) < 7.6 or math.hypot(x + 7.5, y - 6.5) < 3.4:
            continue
        made += 1
        s = random.uniform(0.8, 1.5)
        add("Pine.%02d" % made, pine, world, (x, y, z - 0.05), (0, 0, random.uniform(0, 6.28)), (s, s, s * random.uniform(0.9, 1.25)), solid=True, radius=0.3)
        if made == 38:
            break
    for k in range(16):
        a = random.uniform(0, 6.28)
        r = random.uniform(11.5, 15)
        x, y = r * math.cos(a), r * math.sin(a) / 1.15
        add("Rock.%02d" % (k + 1), rock, world, (x, y, height(x, y)), (0, 0, random.uniform(0, 6)), [random.uniform(0.5, 1.6) for _ in range(3)])

    # -- the house: pictures, a normal map, glass that glows
    colour, normal, rough = bricks()
    wall = material("Bricks", (1, 1, 1))
    nt, bsdf = wall.node_tree, wall.node_tree.nodes["Principled BSDF"]
    for img, socket in ((colour, "Base Color"), (rough, "Roughness")):
        t = node(wall, "ShaderNodeTexImage", image=img)
        nt.links.new(t.outputs["Color"], bsdf.inputs[socket])
    t, nm = node(wall, "ShaderNodeTexImage", image=normal), node(wall, "ShaderNodeNormalMap")
    nt.links.new(t.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    tiles, wood = material("Roof", (0.38, 0.07, 0.05), 0.7), material("Wood", (0.30, 0.16, 0.075), 0.8)
    glass = material("Window", (0.05, 0.05, 0.05), 0.2, glow=(1.0, 0.62, 0.25), strength=4.0)
    h = Shape().box((0, 0, 1.15), (4, 3.2, 2.5), 0, uv=0.5)
    n = len(h.v)
    h.v += [Vector(p) for p in ((-2.35, -2, 2.25), (2.35, -2, 2.25), (2.35, 2, 2.25), (-2.35, 2, 2.25), (-2.1, 0, 4), (2.1, 0, 4))]
    for ids in ((0, 1, 5, 4), (2, 3, 4, 5)):
        h._face([n + i for i in ids], 1, False, [(0, 0), (1, 0), (1, 1), (0, 1)])
    for ids in ((1, 2, 5), (3, 0, 4)):
        h._face([n + i for i in ids], 1, False, [(0, 0), (1, 0), (0.5, 1)])
    h._face([n + 3, n + 2, n + 1, n], 1, False, [(0, 0), (1, 0), (1, 1), (0, 1)])
    h.box((0.2, -1.62, 0.85), (0.95, 0.12, 1.75), 2).box((-1.2, -1.62, 1.3), (0.8, 0.08, 0.8), 3).box((1.4, -1.62, 1.3), (0.55, 0.08, 0.8), 3)
    h.box((1.2, 0.7, 3.5), (0.5, 0.5, 1.4), 0, uv=0.5)
    hx, hy = 4.2, 1.6
    house = add("House", h.mesh("House", wall, tiles, wood, glass), world, (hx, hy, height(hx, hy) - 0.05), solid=True)

    # -- the windmill: an object with an action of its own
    white = material("Plaster", (0.75, 0.72, 0.66), 0.9)
    mx, my = -7.5, 6.5
    mill = Shape().lathe([(1.35, -0.4), (0.95, 3.4)], 14, mat=0, smooth=True).lathe([(1.2, 3.35), (0.03, 4.5)], 14, mat=1, smooth=False)
    mill.box((0, -1.2, 0.75), (0.8, 0.3, 1.6), 2)
    mill = add("Windmill", mill.mesh("Windmill", white, tiles, wood), world, (mx, my, height(mx, my)), (0, 0, 0.5), solid=True, radius=1.4)
    arms = Shape().ball((0, 0, 0), 0.22, 0, 10, 6)
    for k in range(4):
        t = Euler((0, math.pi / 2 * k, 0)).to_matrix()
        arms.box(t @ Vector((0, 0, 1.2)), (0.1, 0.08, 2.4), 0, turn=t.to_4x4().to_3x3()).box(t @ Vector((0.3, 0.02, 1.5)), (0.55, 0.03, 1.7), 1, turn=t)
    sails = add("Sails", arms.mesh("Sails", wood, white), world, (0, -1.25, 3.2), parent=mill)
    for f, a in ((1, 0.0), (97, 2 * math.pi)):
        sails.rotation_euler.y = a
        sails.keyframe_insert("rotation_euler", index=1, frame=f)
    sails.animation_data.action.name = "spin"
    set_linear(sails.animation_data.action)

    # -- the statue, metal
    gold = material("Gold", (0.95, 0.62, 0.22), 0.25, 1.0)
    base = add("Pedestal", Shape().box((0, 0, 0.3), (1.2, 1.2, 0.6), 0, 0.85).mesh("Pedestal", stone), world, (0.2, -5.4, height(0.2, -5.4)), solid=True)
    ring = []
    for i in range(28):
        for k in range(14):
            a, b = 2 * math.pi * i / 28, 2 * math.pi * k / 14
            ring.append(((0.42 + 0.14 * math.cos(b)) * math.cos(a), 0.14 * math.sin(b), (0.42 + 0.14 * math.cos(b)) * math.sin(a)))
    me = D.meshes.new("Ring")
    me.from_pydata(ring, [], [(i * 14 + k, i * 14 + (k + 1) % 14, (i + 1) % 28 * 14 + (k + 1) % 14, (i + 1) % 28 * 14 + k) for i in range(28) for k in range(14)])
    me.polygons.foreach_set("use_smooth", [True] * 392)
    me.materials.append(gold)
    add("Golden Ring", me, world, (0, 0, 1.15), (0, 0, 0.5), parent=base)

    hero(play)
    slime(play)

    # -- game data: things without a mesh, only a place and properties
    start = add("Start", None, play, (3.4, -4.0, height(3.4, -4.0)), kind="start")
    start.empty_display_type = "SINGLE_ARROW"
    # the coin's model is hidden: the game draws it at every "coin" empty
    coin = add("Coin Model", Shape().lathe([(0.26, -0.035), (0.26, 0.035)], 20, mat=0).mesh("Coin", gold), play, (0, 0, -3), (math.pi / 2, 0, 0))
    coin.hide_viewport = coin.hide_render = False
    coin.hide_set(True)
    coin.hide_render = True
    for k in range(10):
        a = 2 * math.pi * k / 10 + 0.3
        x, y = 3.5 + 6.2 * math.cos(a), -1 + 6.2 * math.sin(a)
        c = add("Coin.%02d" % (k + 1), None, play, (x, y, height(x, y) + 0.55), kind="coin", value=1 if k % 3 else 5)
        c.empty_display_type, c.empty_display_size = "SPHERE", 0.26
    C.scene["title"] = "Windmill Island"
    C.scene["goal"] = 10

    # -- light
    w = D.worlds.new("Sky") if C.scene.world is None else C.scene.world
    C.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.33, 0.55, 0.85, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.75
    w.color = (0.33, 0.55, 0.85)
    sun = D.lights.new("Sun", "SUN")
    sun.energy, sun.color, sun.angle = 3.2, (1, 0.92, 0.78), 0.0
    add("Sun", sun, lights, (0, 0, 12), (math.radians(48), math.radians(8), math.radians(-35)))
    lamp = D.lights.new("Lamp", "POINT")
    lamp.energy, lamp.color, lamp.shadow_soft_size = 60, (1, 0.6, 0.28), 0.05
    add("Lamp", lamp, lights, (hx - 1.2, hy - 2.3, 1.9))
    spot = D.lights.new("Spot", "SPOT")
    spot.energy, spot.spot_size, spot.spot_blend, spot.shadow_soft_size = 350, math.radians(38), 0.4, 0.05
    s = add("Spot", spot, lights, (1.6, -7.6, 3.4))
    s.rotation_euler = (Vector((0.2, -5.4, 1.4)) - s.location).to_track_quat("-Z", "Y").to_euler()
    cam = D.cameras.new("Camera")
    cam.lens, cam.clip_end = 32, 200
    o = add("Camera", cam, lights, (11.5, -15.5, 7.4))
    o.rotation_euler = (Vector((0.8, 0.2, 1.2)) - o.location).to_track_quat("-Z", "Y").to_euler()
    C.scene.camera = o


def hero(where):
    """A character of blocks with nine bones and three actions, and a hat that hangs from the head bone."""
    skin, cloth, dark, red = (material("Skin", (0.75, 0.45, 0.30), 0.7), material("Cloth", (0.05, 0.22, 0.55), 0.8), material("Trousers", (0.06, 0.06, 0.09), 0.85),
                              material("Hat", (0.65, 0.05, 0.04), 0.6))
    arm = D.armatures.new("Hero Rig")
    rig = add("Hero", arm, where, (3.4, -4.0, height(3.4, -4.0)), kind="hero", speed=3.2, hp=100)
    C.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = {"hips": ((0, 0, 0.62), (0, 0, 0.8), None), "body": ((0, 0, 0.8), (0, 0, 1.18), "hips"), "head": ((0, 0, 1.18), (0, 0, 1.6), "body")}
    for side, x in (("L", 1), ("R", -1)):
        bones["arm." + side] = ((0.2 * x, 0, 1.12), (0.46 * x, 0, 0.82), "body")
        bones["leg." + side] = ((0.1 * x, 0, 0.62), (0.1 * x, -0.02, 0.33), "hips")
        bones["foot." + side] = ((0.1 * x, -0.02, 0.33), (0.1 * x, 0, 0.0), "leg." + side)
    for name, (head, tail, up) in bones.items():
        b = arm.edit_bones.new(name)
        b.head, b.tail = head, tail
        if up:
            b.parent = arm.edit_bones[up]
    bpy.ops.object.mode_set(mode="OBJECT")
    s, parts = Shape(), []

    def part(bone, make):
        first = len(s.v)
        make()
        parts.append((bone, range(first, len(s.v))))
    part("hips", lambda: s.box((0, 0, 0.68), (0.34, 0.22, 0.2), 2))
    part("body", lambda: s.box((0, 0, 0.97), (0.38, 0.24, 0.42), 1, 0.9))
    part("head", lambda: s.ball((0, 0, 1.39), 0.2, 0, 14, 9).box((0, -0.2, 1.38), (0.05, 0.06, 0.05), 0))
    for side, x in (("L", 1), ("R", -1)):
        turn = Vector((0.26 * x, 0, -0.30)).to_track_quat("-Z", "Y").to_matrix()
        part("arm." + side, lambda: s.box((0.32 * x, 0, 0.98), (0.11, 0.12, 0.4), 1, turn=turn).ball((0.48 * x, 0, 0.8), 0.075, 0, 8, 6))
        part("leg." + side, lambda: s.box((0.1 * x, 0, 0.47), (0.14, 0.17, 0.32), 2))
        part("foot." + side, lambda: s.box((0.1 * x, 0, 0.2), (0.13, 0.16, 0.28), 2).box((0.1 * x, -0.06, 0.05), (0.15, 0.3, 0.1), 3))
    body = add("Hero Body", s.mesh("Hero Body", skin, cloth, dark, red), where, parent=rig)
    for bone, ids in parts:
        body.vertex_groups.new(name=bone).add(list(ids), 1.0, "REPLACE")
    # knees and elbows bend softly: the tops of the lower legs follow both bones
    for side in "LR":
        ids = [v.index for v in body.data.vertices if 0.3 < v.co.z < 0.36 and (v.co.x > 0) == (side == "L")]
        for g in ("leg.", "foot."):
            body.vertex_groups[g + side].add(ids, 0.5, "REPLACE")
    body.modifiers.new("Armature", "ARMATURE").object = rig
    hat = Shape().lathe([(0.3, 0.0), (0.31, 0.03), (0.17, 0.05), (0.15, 0.22), (0.01, 0.25)], 14, mat=0, smooth=False)
    hat = add("Hero Hat", hat.mesh("Hat", red), where)
    hat.parent, hat.parent_type, hat.parent_bone = rig, "BONE", "head"
    C.view_layer.update()
    hat.matrix_world = rig.matrix_world @ Matrix.Translation((0, 0.01, 1.5)) @ Euler((math.radians(-6), 0, 0)).to_matrix().to_4x4()

    ad = rig.animation_data_create()
    for b in rig.pose.bones:
        b.rotation_mode = "XYZ"

    def action(name, frames, pose):
        a = D.actions.new(name)
        a.use_fake_user = a.use_cyclic = True
        ad.action = a
        for f in range(0, frames + 1, 4):
            t = 2 * math.pi * f / frames
            values = pose(t)
            for b in rig.pose.bones:
                b.rotation_euler = values.get(b.name, (0, 0, 0))
                b.keyframe_insert("rotation_euler", frame=f + 1)
            rig.pose.bones["hips"].location = (0, values.get("up", 0), 0)
            rig.pose.bones["hips"].keyframe_insert("location", frame=f + 1)
    q = math.sin
    action("idle", 48, lambda t: {"body": (0.03 * q(t), 0, 0), "head": (0.02 * q(t), 0.12 * q(t), 0), "arm.L": (0, 0, 0.05 * q(t)), "arm.R": (0, 0, -0.05 * q(t)), "up": 0.01 * q(t)})
    action("walk", 24, lambda t: {"leg.L": (0.75 * q(t), 0, 0), "leg.R": (-0.75 * q(t), 0, 0), "foot.L": (-0.45 + 0.45 * q(t + 1), 0, 0), "foot.R": (-0.45 - 0.45 * q(t + 1), 0, 0),
                                  "arm.L": (-0.6 * q(t), 0, 0), "arm.R": (0.6 * q(t), 0, 0), "body": (0.05, 0.1 * q(t), 0), "up": 0.04 * abs(q(t))})
    action("wave", 48, lambda t: {"arm.R": (0, 0, -2.2 + 0.4 * q(t * 3)), "head": (0, 0, 0.12 * q(t)), "body": (0, 0, 0.04 * q(t))})
    ad.action = D.actions["idle"]


def slime(where):
    """A ball with three shape keys, animated by an action of the keys."""
    green = material("Slime", (0.10, 0.62, 0.22), 0.15)
    black = material("Eyes", (0.01, 0.01, 0.01), 0.1)
    s = Shape().lathe([(1e-5, 0.0), (0.42, 0.02), (0.52, 0.18), (0.45, 0.42), (0.26, 0.6), (1e-5, 0.66)], 22, mat=0)
    for x in (-0.15, 0.15):
        s.ball((x, -0.43, 0.4), 0.06, 1, 10, 7)
    x, y = 8.2, -3.4
    o = add("Slime", s.mesh("Slime", green, black), where, (x, y, height(x, y)), (0, 0, -0.6), kind="slime", solid=True, radius=0.5)
    o.shape_key_add(name="Basis")
    squash, stretch, lean = o.shape_key_add(name="squash"), o.shape_key_add(name="stretch"), o.shape_key_add(name="lean")
    for i, v in enumerate(o.data.vertices):
        c = v.co
        squash.data[i].co = (c.x * 1.3, c.y * 1.3, c.z * 0.62)
        stretch.data[i].co = (c.x * 0.8, c.y * 0.8, c.z * 1.4)
        lean.data[i].co = (c.x + 0.5 * c.z * c.z, c.y, c.z)
    keys = o.data.shape_keys
    for f, a, b in ((1, 1, 0), (9, 0, 1), (17, 0.2, 0.3), (25, 1, 0)):
        squash.value, stretch.value = a, b
        squash.keyframe_insert("value", frame=f)
        stretch.keyframe_insert("value", frame=f)
    keys.animation_data.action.name = "bounce"
    keys.animation_data.action.use_cyclic = True


def setup():
    for o in list(D.objects):
        D.objects.remove(o)
    for c in list(D.collections):
        D.collections.remove(c)
    for block in (D.meshes, D.materials, D.lights, D.cameras):
        for x in list(block):
            block.remove(x)
    r = C.scene.render
    r.resolution_x, r.resolution_y, r.fps = 1280, 720, 24
    C.scene.frame_start, C.scene.frame_end = 1, 96
    build()
    C.scene.frame_set(1)
    C.view_layer.update()


def forget_paths():
    """Blender keeps the folder of every file browser in the .blend: by default Documents, with the account's name in it."""
    for screen in D.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params is not None:
                    space.params.directory = b"-" * 250          # what is behind the end of a shorter text would stay in the file
                    space.params.directory = b""
    C.scene.render.filepath = "//"
    C.scene.render.use_stamp_filename = False                    # else the rendered picture says where the .blend is


if __name__ == "__main__":
    import check_files
    import gmblender_link
    setup()
    forget_paths()
    os.makedirs(os.path.join(ROOT, "samples"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "samples", "island.blend"), compress=True)
    path, warnings = gmblender_link.export.save(C, os.path.join(ROOT, "source", "GMBlender_gml", "datafiles", "island"))
    print("sample:", os.path.getsize(path), warnings)
    made = [os.path.join(ROOT, "samples", "island.blend"), path, os.path.splitext(path)[0] + ".json"]
    if "--picture" in sys.argv:
        s = C.scene
        s.render.engine, s.cycles.samples, s.cycles.use_denoising, s.render.resolution_percentage = "CYCLES", 48, True, 75
        s.render.filepath = os.path.join(ROOT, "samples", "island.png")
        bpy.ops.render.render(write_still=True)
        made.append(s.render.filepath)
    bad = check_files.check(made)
    print("sample:", "FAILED, paths of this computer in the files: %s" % bad if bad else "no paths of this computer in the files")
    sys.stdout.flush()
    if bad:
        os._exit(1)
