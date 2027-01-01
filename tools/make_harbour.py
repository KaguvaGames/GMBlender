# SPDX-License-Identifier: MIT
"""Makes the demo's second scene, "Lantern Harbour", from nothing: no downloaded models or pictures.

    blender --background --factory-startup --python tools/make_harbour.py -- <repository> [--picture <file>] [--night]

Writes samples/harbour.blend and, with the add-on's own "Save for the game", datafiles/harbour.glb + harbour.json. The soft dark in corners is
calculated here and kept in each mesh's vertex colours, which Blender and the game both multiply with the material's colour."""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_sample as sample  # noqa: E402
from make_sample import C, D, ROOT, Shape, add, collection, key, node, picture  # noqa: E402

random.seed(11)
LOOSE = set()       # what somebody will move: it darkens only itself


def smooth(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def paint(name, colour, rough=0.8, metal=0.0, glow=None, strength=1.0, spec=0.4):
    """A material whose colour is multiplied with the mesh's vertex colours"""
    m = sample.material(name, colour, rough, metal, glow, strength)
    b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Specular IOR Level"].default_value = spec
    mix = node(m, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY", name="Colour", label="Colour")
    mix.inputs[0].default_value = 1.0
    mix.inputs[6].default_value = (*colour, 1)
    v = node(m, "ShaderNodeVertexColor", layer_name="Shade")
    m.node_tree.links.new(v.outputs["Color"], mix.inputs[7])
    m.node_tree.links.new(mix.outputs[2], b["Base Color"])
    mix.location, v.location = (-250, 200), (-480, 100)
    return m


def light_only(name, colour, strength, image=None):
    """Only shines; with a picture its alpha says where"""
    m = sample.material(name, (0, 0, 0), 1.0, glow=colour, strength=strength, two=True)
    b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Specular IOR Level"].default_value = 0
    if image is not None:
        t = node(m, "ShaderNodeTexImage", image=image, extension="EXTEND")
        m.node_tree.links.new(t.outputs["Alpha"], b["Alpha"])
        m.surface_render_method = "BLENDED"
    return m


def fade(name, values):
    """A picture that is only alpha"""
    h, w = values.shape
    img = D.images.new(name, w, h, alpha=True)
    a = np.ones((h, w, 4), np.float32)
    a[..., 3] = values[::-1]
    img.pixels.foreach_set(a.ravel())
    img.pack()
    return img


# -- the ground ------------------------------------------------------------------------------------------------------
PADS = [(-5.0, 2.6, 2.3, 1.55), (-1.3, 5.4, 2.4, 2.35), (-6.6, -2.2, 1.9, 1.0), (2.2, 2.4, 2.1, 1.65), (6.6, -1.4, 2.1, 1.05), (5.2, 6.6, 2.3, 4.6), (0.2, -3.0, 3.0, 1.0)]


def height(x, y):
    a = math.atan2(y, x)
    edge = 10.6 + 1.1 * math.sin(a * 3 + 0.6) + 1.3 * noise.noise(Vector((math.cos(a) * 1.7, math.sin(a) * 1.7, 4)))
    r = math.hypot(x, y * 1.06)
    n = noise.noise(Vector((x * 0.35, y * 0.35, 2)))
    z = 1.0 + 1.2 * smooth(0.5, 5.5, y) + 0.12 * n
    z += 2.5 * math.exp(-((x - 5.2) ** 2 + (y - 6.6) ** 2) / 9.5)
    for px, py, pr, pz in PADS:
        k = 1 - smooth(pr * 0.72, pr * 1.25, math.hypot(x - px, y - py))
        z += (pz - z) * k
    cliff = smooth(edge + 0.2, edge - 1.1, r)
    rough = 0.5 * noise.noise(Vector((x * 1.1, y * 1.1, 8))) * (1 - cliff) * cliff * 4
    return -1.6 + (z + 1.6) * cliff + rough


def ground(where):
    n, side = 170, 28.0
    grid = [(x * side / n - side / 2, y * side / n - side / 2) for y in range(n + 1) for x in range(n + 1)]
    v = [(x, y, height(x, y)) for x, y in grid]
    f = [(y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x) for y in range(n) for x in range(n)]
    f = [q for q in f if max(v[i][2] for i in q) > -1.5]
    me = D.meshes.new("Island")
    me.from_pydata(v, [], f)
    me.polygons.foreach_set("use_smooth", [True] * len(f))
    tint = np.empty((len(v), 3), np.float32)
    paths = [((0.9, -9.4), (0.4, -4.6)), ((0.2, -3), (-4.2, 0.4)), ((0.2, -3), (-6.0, -3.6)), ((0.2, -3), (5.6, -2.6)), ((0.6, -1), (1.9, 0.6)), ((-1.6, 1.0), (-1.4, 3.4)), ((2.6, 0.4), (4.4, 4.4)), ((0.2, -3), (-1.6, 1.0))]
    for i, (x, y, z) in enumerate(v):
        e = 0.12
        slope = math.hypot(height(x + e, y) - z, height(x, y + e) - z) / e
        spot = noise.noise(Vector((x * 0.7, y * 0.7, 1)))
        fine = noise.noise(Vector((x * 4, y * 4, 3)))
        grass = np.array((0.115, 0.215, 0.050)) * (1 + 0.42 * spot + 0.18 * fine)
        grass = grass + np.array((0.10, 0.05, 0.0)) * max(0, spot) * 0.7
        rock = np.array((0.215, 0.185, 0.185)) * (1 + 0.3 * fine + 0.2 * math.sin(z * 9 + spot * 3))
        wet = np.array((0.075, 0.085, 0.10))
        c = grass + (rock - grass) * smooth(0.75, 1.25, slope + 0.2 * fine)
        near = 99.0
        for (ax, ay), (bx, by) in paths:
            dx, dy = bx - ax, by - ay
            t = min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            near = min(near, math.hypot(x - ax - t * dx, y - ay - t * dy))
        near = min(near, max(0, math.hypot(x - 0.2, y + 3.0) - 1.9))
        way = 1 - smooth(0.45, 0.75, near + 0.18 * fine)
        cell = noise.cell(Vector((x * 3.1 + 0.4 * noise.noise(Vector((x, y, 0))), y * 3.1, 0)))
        c = c + (np.array((0.36, 0.29, 0.225)) * (0.82 + 0.3 * abs(cell)) - c) * way * (z > 0.6)
        c = wet + (c - wet) * smooth(-0.1, 0.45, z)
        tint[i] = c
    tint.tofile(os.devnull)
    me["tint"] = 1
    a = me.color_attributes.new("Tint", "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.concatenate([tint, np.ones((len(tint), 1), np.float32)], 1).ravel())
    me.materials.append(paint("Ground", (1, 1, 1), 0.95, spec=0.15))
    return add("Island", me, where)


# -- things ----------------------------------------------------------------------------------------------------------
M = {}


def mats():
    M["stone"] = paint("Stone", (0.27, 0.25, 0.26), 0.9)
    M["wood"] = paint("Wood", (0.30, 0.165, 0.085), 0.8)
    M["dark"] = paint("Dark Wood", (0.105, 0.058, 0.038), 0.75)
    M["plaster"] = paint("Plaster", (0.72, 0.60, 0.45), 0.9)
    M["white"] = paint("White Paint", (0.78, 0.74, 0.68), 0.55)
    M["red"] = paint("Red Paint", (0.62, 0.070, 0.045), 0.5)
    M["iron"] = paint("Iron", (0.055, 0.060, 0.075), 0.45, 0.6)
    M["glass"] = paint("Window", (0.05, 0.05, 0.06), 0.25, glow=(1.0, 0.40, 0.085), strength=2.1)
    M["sail"] = paint("Sail", (0.74, 0.24, 0.10), 0.9)
    M["leaf"] = paint("Leaves", (0.075, 0.205, 0.085), 0.9, spec=0.15)
    M["gold leaf"] = paint("Autumn Leaves", (0.62, 0.235, 0.045), 0.9, spec=0.15)
    M["rope"] = paint("Rope", (0.33, 0.24, 0.14), 0.95)
    for n, c in (("Teal", (0.050, 0.235, 0.250)), ("Coral", (0.62, 0.135, 0.075)), ("Plum", (0.215, 0.080, 0.200)), ("Slate", (0.115, 0.165, 0.290)), ("Moss", (0.150, 0.225, 0.085))):
        M[n] = paint("Roof " + n, c, 0.7)
    for n, c in (("Lantern Red", (1.0, 0.10, 0.03)), ("Lantern Gold", (1.0, 0.48, 0.10)), ("Lantern Pink", (1.0, 0.18, 0.24)), ("Lantern Teal", (0.08, 0.75, 0.62))):
        M[n] = paint(n, [x * 0.6 for x in c], 0.6, glow=c, strength=0.95)


def house(name, x, y, turn, w, d, h, wall, roof, where, storeys=1, loose=False, tall=1.0):
    s, W, R, B, G, S = Shape(), 0, 1, 2, 3, 4
    s.box((0, 0, 0.10), (w + 0.18, d + 0.18, 0.7), S)
    s.box((0, 0, 0.4 + h / 2), (w, d, h), W)
    top = 0.4 + h
    for i in (-1, 1):
        for j in (-1, 1):
            s.box((i * w / 2, j * d / 2, 0.4 + h / 2), (0.15, 0.15, h), B)
    for k in range(1, storeys + 1):
        z = 0.4 + h * k / storeys
        s.box((0, 0, z - 0.06), (w + 0.12, d + 0.12, 0.13), B)
    # the gable walls, and a roof of overlapping rows of boards
    rise = d * 0.62 * tall
    n = len(s.v)
    s.v += [Vector(p) for p in ((-w / 2, -d / 2, top), (-w / 2, d / 2, top), (-w / 2, 0, top + rise), (w / 2, -d / 2, top), (w / 2, d / 2, top), (w / 2, 0, top + rise))]
    s._face([n + 1, n, n + 2], W, False, [(0, 0)] * 3)
    s._face([n + 3, n + 4, n + 5], W, False, [(0, 0)] * 3)
    slope, a = math.hypot(d / 2 + 0.32, rise * (d / 2 + 0.32) / (d / 2)), math.atan2(rise, d / 2)
    rows = max(5, round(slope / 0.36))
    for side in (-1, 1):
        for k in range(rows):
            t = (k + 0.5) / rows
            c = Vector((0, side * (d / 2 + 0.32) * (1 - t), top + rise * t - 0.32 * rise / (d / 2) * (1 - t) + 0.07))
            s.box(c, (w + 0.62 + 0.02 * (k % 2), slope / rows + 0.09, 0.075), R, turn=Euler((side * -(a - 0.10), 0, 0)).to_matrix())
    s.box((0, 0, top + rise + 0.10), (w + 0.70, 0.17, 0.15), B)
    for i in (-1, 1):       # boards along the gables
        for side in (-1, 1):
            c = Vector((i * (w / 2 + 0.32), side * (d / 4 + 0.14), top + rise / 2 - 0.12))
            s.box(c, (0.07, slope + 0.05, 0.17), B, turn=Euler((side * -a, 0, 0)).to_matrix())
    # chimney
    s.box((w * 0.27, d * 0.16, top + rise * 0.95), (0.42, 0.42, rise * 0.95 + 0.4), S).box((w * 0.27, d * 0.16, top + rise * 1.42 + 0.22), (0.54, 0.54, 0.11), S)

    def window(cx, cz, side, ww=0.5, hh=0.62):
        """side: 0 front, 1 right, 2 back, 3 left"""
        t = Matrix.Rotation(math.pi / 2 * side, 3, "Z")
        o = (d if side % 2 == 0 else w) / 2
        for c, size, m in (((cx, -o - 0.015, cz), (ww, 0.05, hh), G), ((cx, -o - 0.03, cz + hh / 2 + 0.04), (ww + 0.2, 0.12, 0.09), B), ((cx, -o - 0.05, cz - hh / 2 - 0.04), (ww + 0.24, 0.17, 0.08), B),
                           ((cx - ww / 2 - 0.04, -o - 0.03, cz), (0.08, 0.10, hh), B), ((cx + ww / 2 + 0.04, -o - 0.03, cz), (0.08, 0.10, hh), B), ((cx, -o - 0.035, cz), (0.045, 0.07, hh), B), ((cx, -o - 0.035, cz), (ww, 0.07, 0.045), B)):
            s.box(t @ Vector(c), size, m, turn=t)
    s.box((0, -d / 2 - 0.03, 0.4 + 0.52), (0.66, 0.10, 1.12), B).box((0, -d / 2 - 0.07, 0.4 + 0.50), (0.50, 0.08, 1.0), R).box((0, -d / 2 - 0.28, 0.32), (0.9, 0.5, 0.14), S)
    s.box((0, -d / 2 - 0.26, 0.4 + 1.24), (0.95, 0.56, 0.07), R, turn=Euler((0.42, 0, 0)).to_matrix())
    for k in range(storeys):
        z = 0.4 + h * (k + 0.5) / storeys + 0.08
        for cx in ((-w * 0.33, w * 0.33) if k == 0 else (-w * 0.3, 0, w * 0.3) if w > 2.6 else (-w * 0.24, w * 0.24)):
            window(cx, z, 0)
        for side in (1, 3):
            for cx in (-d * 0.24, d * 0.24):
                window(cx, z, side, 0.44)
    for side in (1, 3):
        window(0, top + rise * 0.36, side, 0.38, 0.42)
    z = 1.05 if (x, y) == (6.6, -1.4) else height(x, y)
    o = add(name, s.mesh(name, wall, roof, M["dark"], M["glass"], M["stone"]), where, (x, y, z - 0.12), (0, 0, turn), solid=True, kind="house")
    if loose:
        LOOSE.add(o)
    return o


def lighthouse(where):
    x, y = 5.2, 6.6
    z = height(x, y) - 0.15
    s = Shape()
    s.lathe([(1.75, 0), (1.75, 0.25), (1.6, 0.42), (1.48, 0.45)], 28, mat=0, smooth=False)
    r0, r1, tall, n = 1.35, 0.86, 7.0, 7
    for k in range(n):
        a, b = k / n, (k + 1) / n
        s.lathe([(r0 + (r1 - r0) * (a + (b - a) * t), 0.45 + tall * (a + (b - a) * t)) for t in (0, 0.25, 0.5, 0.75, 1)], 32, mat=2 if k % 2 else 1)
    top = 0.45 + tall
    s.lathe([(r1, top - 0.1), (r1 + 0.42, top + 0.18), (r1 + 0.46, top + 0.30), (0.4, top + 0.31)], 32, mat=1, smooth=False)
    for i in range(16):
        a = 2 * math.pi * i / 16
        s.box(((r1 + 0.38) * math.cos(a), (r1 + 0.38) * math.sin(a), top + 0.56), (0.045, 0.045, 0.55), 3)
    for zz in (0.60, 0.84):
        s.lathe([(r1 + 0.36, top + zz - 0.022), (r1 + 0.405, top + zz), (r1 + 0.36, top + zz + 0.022), (r1 + 0.335, top + zz), (r1 + 0.36, top + zz - 0.022)], 32, mat=3)
    s.lathe([(0.62, top + 0.30), (0.62, top + 0.46), (0.56, top + 0.47)], 20, mat=2, smooth=False)
    s.lathe([(0.50, top + 0.46), (0.50, top + 1.45)], 20, mat=4)
    for i in range(8):
        a = 2 * math.pi * i / 8
        s.box((0.55 * math.cos(a), 0.55 * math.sin(a), top + 0.95), (0.06, 0.06, 1.05), 3)
    s.lathe([(0.80, top + 1.42), (0.80, top + 1.50), (0.50, top + 1.86), (0.12, top + 2.18), (0.05, top + 2.22), (0.04, top + 2.62), (0.0001, top + 2.66)], 24, mat=2, smooth=False)
    s.ball((0, 0, top + 2.42), 0.10, 3, 12, 8)
    s.box((0, -1.42, 1.0), (0.72, 0.30, 1.35), 5).box((0, -1.55, 1.75), (0.95, 0.42, 0.10), 2)
    for k, zz in enumerate((2.75, 4.6, 6.3)):
        a = -math.pi / 2 + (0.35, -0.3, 0.2)[k]
        r = r0 + (r1 - r0) * (zz - 0.45) / tall
        t = Matrix.Rotation(a + math.pi / 2, 3, "Z")
        s.box(t @ Vector((0, -r + 0.02, zz)), (0.34, 0.16, 0.56), 5, turn=t).box(t @ Vector((0, -r - 0.035, zz)), (0.22, 0.10, 0.42), 4, turn=t)
    o = add("Lighthouse", s.mesh("Lighthouse", M["stone"], M["white"], M["red"], M["iron"], M["lamp"], M["dark"]), where, (x, y, z), (0, 0, -0.35), solid=True, radius=1.8)
    # the beam: two long fans of light that turn
    n = 64
    u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, n))
    beam = light_only("Light Beam", (1.0, 0.74, 0.40), 1.1, fade("beam", (0.42 * (1 - u) ** 1.6 * np.clip(1 - v * v, 0, 1) ** 1.3).astype(np.float32)))
    s = Shape()
    for turn in (0, math.pi):
        for up in (0.0, math.pi / 3, -math.pi / 3):
            t = Matrix.Rotation(turn, 3, "Z") @ Matrix.Rotation(up, 3, "X")
            k = len(s.v)
            s.v += [t @ Vector(p) for p in ((0.5, -0.32, 0), (17, -2.3, 0), (17, 2.3, 0), (0.5, 0.32, 0))]
            s._face([k, k + 1, k + 2, k + 3], 0, False, [(0, 0), (1, 0), (1, 1), (0, 1)])
    b = add("Beam", s.mesh("Beam", beam), where, (0, 0, top + 0.96), parent=o)
    for f, a in ((1, 0.35), (241, 0.35 + 2 * math.pi)):
        b.rotation_euler.z = a
        b.keyframe_insert("rotation_euler", index=2, frame=f)
    b.animation_data.action.name = "turn"
    sample.set_linear(b.animation_data.action)
    return o


def boat(name, x, y, turn, paint_, where, sail=True, size=1.0):
    s = Shape()
    n, rows = 14, 5
    k0 = len(s.v)
    for i in range(n + 1):          # the hull: ribs from the stern to the bow
        t = i / n
        wide = 0.62 * math.sin(math.pi * min(1, 0.22 + t * 0.78)) ** 0.7 * (1 - smooth(0.55, 1.0, t) * 0.97)
        up = 0.52 + 0.36 * t ** 3 + 0.12 * (1 - t) ** 3
        for j in range(rows * 2 + 1):
            a = (j / rows - 1)
            s.v.append(Vector((-1.5 + 3.3 * t, wide * math.copysign(abs(a) ** 0.62, a), -0.12 + (up + 0.12) * abs(a) ** 1.9)))
    m = rows * 2 + 1
    for i in range(n):
        for j in range(m - 1):
            s._face([k0 + i * m + j, k0 + (i + 1) * m + j, k0 + (i + 1) * m + j + 1, k0 + i * m + j + 1], 0 if 1 < j < m - 3 else 1, True, [(0, 0)] * 4)
    s._face([k0 + j for j in range(m)], 0, False, [(0, 0)] * m)
    for i in range(n):              # the rail
        for j in (0, m - 1):
            a, b = s.v[k0 + i * m + j], s.v[k0 + (i + 1) * m + j]
            s.box((a + b) / 2, ((b - a).length + 0.04, 0.09, 0.07), 2, turn=(b - a).to_track_quat("X", "Z").to_matrix())
    for px in (-0.95, -0.1, 0.65):
        s.box((px, 0, 0.36), (0.26, 0.98 if px < 0.5 else 0.72, 0.05), 2)
    s.box((-0.2, 0, 0.16), (2.3, 0.62, 0.05), 2)
    mats_ = [paint_, M["white"], M["wood"], M["sail"], M["Lantern Gold"], M["dark"]]
    if sail:
        s.lathe([(0.055, 0.1), (0.035, 3.5)], 10, (0.25, 0, 0), 5)
        s.box((-0.45, 0, 0.98), (1.65, 0.06, 0.06), 5)
        k0, a, b = len(s.v), 9, 9
        for i in range(a + 1):
            for j in range(b + 1):
                u, v = i / a, j / b
                x_ = 0.20 - (1.42 * (1 - v) + 0.05) * u
                s.v.append(Vector((x_, 0.34 * math.sin(math.pi * u) * math.sin(math.pi * (0.15 + v * 0.8)) * (1 - v * 0.6), 1.05 + 2.3 * v)))
        for i in range(a):
            for j in range(b):
                q = [k0 + i * (b + 1) + j, k0 + (i + 1) * (b + 1) + j, k0 + (i + 1) * (b + 1) + j + 1, k0 + i * (b + 1) + j + 1]
                s._face(q, 3 if (j // 2) % 2 == 0 else 1, True, [(0, 0)] * 4)
    s.lathe([(0.028, 0.6), (0.028, 1.25)], 6, (1.45, 0, 0), 5).ball((1.45, 0, 1.32), 0.13, 4, 12, 8)
    o = add(name, s.mesh(name, *mats_), where, (x, y, 0.02), (0, 0, turn), size, kind="boat")
    LOOSE.add(o)
    for m_ in (mats_[3], mats_[0]):
        m_.use_backface_culling = False
    p = random.random() * 6
    for f in range(0, 97, 8):       # it rocks
        a = 2 * math.pi * f / 96
        o.location.z = 0.02 + 0.055 * math.sin(a + p)
        o.rotation_euler.x, o.rotation_euler.y = 0.06 * math.sin(a + p + 1), 0.035 * math.sin(a + p + 2.4)
        o.keyframe_insert("location", index=2, frame=f + 1)
        o.keyframe_insert("rotation_euler", index=0, frame=f + 1)
        o.keyframe_insert("rotation_euler", index=1, frame=f + 1)
    o.animation_data.action.name = "rock " + name.split()[0].lower()
    o.animation_data.action.use_cyclic = True
    return o


def tree_meshes():
    out = []
    for name, leaf in (("Fir", M["leaf"]), ("Birch", M["gold leaf"])):
        s = Shape()
        if name == "Fir":
            s.lathe([(0.13, -0.3), (0.09, 0.8)], 9, mat=1)
            for k in range(4):
                s.lathe([(0.08, 0.46 + k * 0.46), (0.78 - k * 0.16, 0.50 + k * 0.46), (0.42 - k * 0.09, 0.86 + k * 0.46), (0.02, 1.25 + k * 0.50)], 13, mat=0, smooth=True)
        else:
            s.lathe([(0.12, -0.3), (0.07, 1.5)], 9, mat=1)
            for c, r in (((0, 0, 1.75), 0.62), ((0.38, 0.1, 1.5), 0.42), ((-0.34, 0.18, 1.48), 0.44), ((0.05, -0.34, 1.42), 0.42), ((-0.05, 0.05, 2.15), 0.42)):
                k = len(s.v)
                s.ball(c, r, 0, 18, 12)
                for i in range(k, len(s.v)):
                    d = s.v[i] - Vector(c)
                    s.v[i] = Vector(c) + d * (1 + 0.16 * noise.noise(s.v[i] * 5))
        out.append(s.mesh(name, leaf, M["wood"] if name == "Fir" else M["white"]))
    return out


def post(where, name, x, y, z, lit, colour="Lantern Gold", turn=0.0):
    s = Shape()
    s.box((0, 0, 0.12), (0.26, 0.26, 0.24), 1, 0.7).lathe([(0.055, 0.2), (0.04, 2.15)], 10, mat=0)
    s.box((0.22, 0, 2.08), (0.52, 0.05, 0.05), 0).lathe([(0.012, 1.86), (0.012, 2.08)], 5, (0.42, 0, 0), 0)
    s.lathe([(0.06, 1.42), (0.13, 1.45), (0.15, 1.62), (0.13, 1.79), (0.06, 1.82)], 16, (0.42, 0, 0), 2)
    s.lathe([(0.17, 1.80), (0.03, 1.92)], 12, (0.42, 0, 0), 0, False).lathe([(0.09, 1.38), (0.09, 1.43)], 12, (0.42, 0, 0), 0, False)
    o = add(name, s.mesh(name, M["iron"], M["stone"], M[colour]), where, (x, y, z), (0, 0, turn))
    if lit:
        glow(where, o, (0.42, 0, 1.62), 1.25)
    return o


def glow(where, parent, at, size, strength=1.0):
    if "glow" not in M:
        n = 64
        y, x = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
        r = np.clip(1 - np.hypot(x, y), 0, 1)
        M["glow"] = light_only("Glow", (1.0, 0.45, 0.13), 1.0, fade("glow", (0.42 * r ** 2.2).astype(np.float32)))
        s = Shape()
        s.v += [Vector(p) for p in ((-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1))]
        s._face([0, 1, 2, 3], 0, False, [(0, 0), (1, 0), (1, 1), (0, 1)])
        M["glow mesh"] = s.mesh("Glow", M["glow"])
    o = add("Glow.%02d" % (1 + sum(x.name.startswith("Glow.") for x in D.objects)), M["glow mesh"], where, at, size=size, parent=parent)
    o.rotation_euler = (-0.25, 0, -parent.rotation_euler.z if parent else 0)
    return o


def string(where, name, a, b, sag, count):
    s, a, b = Shape(), Vector(a), Vector(b)

    def at(t):
        return a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t)))
    n = 24
    for i in range(n):
        p, q = at(i / n), at((i + 1) / n)
        s.box((p + q) / 2, ((q - p).length + 0.01, 0.022, 0.022), 0, turn=(q - p).to_track_quat("X", "Z").to_matrix())
    for i in range(count):
        p = at((i + 1) / (count + 1))
        s.lathe([(0.03, -0.30), (0.10, -0.275), (0.135, -0.19), (0.10, -0.105), (0.03, -0.08)], 12, p, 1 + i % 4)
        s.lathe([(0.045, -0.09), (0.045, -0.045)], 8, p, 0, False)
    return add(name, s.mesh(name, M["dark"], M["Lantern Red"], M["Lantern Gold"], M["Lantern Pink"], M["Lantern Teal"]), where)


def pier(where):
    s = Shape()
    x0, y0, y1 = 0.9, -9.0, -15.2
    z = 0.62
    n = 26
    for i in range(n):
        y = y0 + (y1 - y0) * (i + 0.5) / n
        s.box((x0 + random.uniform(-0.05, 0.05), y, z + random.uniform(-0.012, 0.012)), (1.75 + random.uniform(-0.1, 0.1), 0.205, 0.07), 0, turn=Euler((0, 0, random.uniform(-0.02, 0.02))).to_matrix())
    for i in (-1, 1):
        s.box((x0 + i * 0.62, (y0 + y1) / 2, z - 0.1), (0.12, y0 - y1, 0.14), 1)
        for k in range(5):
            y = y0 - 0.5 + (y1 - y0 + 0.8) * k / 4
            s.lathe([(0.10, -1.4), (0.10, z + 0.42 if k % 2 == 0 else z + 0.12), (0.06, z + 0.46 if k % 2 == 0 else z + 0.14)], 10, (x0 + i * 0.92, y, 0), 1)
            if k % 2 == 0:
                s.lathe([(0.125, z + 0.2), (0.135, z + 0.25), (0.125, z + 0.3)], 10, (x0 + i * 0.92, y, 0), 2)
    add("Pier", s.mesh("Pier", M["wood"], M["dark"], M["rope"]), where, deck=0.66)
    s = Shape()
    for c, r in (((0, 0, 0.17), 0.34), ((0.42, 0.10, 0.17), 0.32), ((0.2, 0.05, 0.50), 0.30)):
        t = Euler((0, 0, r * 4)).to_matrix()
        s.box(c, (r, r, r), 0, turn=t)
        for e in (-1, 1):
            for f in (-1, 1):
                s.box(Vector(c) + t @ Vector((e * r / 2, f * r / 2, 0)), (0.05, 0.05, r + 0.02), 1, turn=t)
    add("Crates", s.mesh("Crates", M["wood"], M["dark"]), where, (1.35, -11.4, z + 0.03), (0, 0, 0.4))
    s = Shape().lathe([(0.16, 0), (0.21, 0.12), (0.225, 0.25), (0.21, 0.38), (0.16, 0.5), (0.13, 0.49)], 16, mat=0)
    for zz in (0.1, 0.4):
        s.lathe([(0.212, zz - 0.02), (0.222, zz), (0.212, zz + 0.02)], 16, mat=1)
    barrel = s.mesh("Barrel", M["wood"], M["iron"])
    for i, (x, y) in enumerate(((0.35, -13.4), (0.72, -13.65), (-3.0, -5.6), (-2.6, -5.9), (4.6, -4.3))):
        add("Barrel.%02d" % (i + 1), barrel, where, (x, y, z + 0.035 if y < -9 else height(x, y) - 0.02))


def sky(where):
    """A dome with the evening in its colours, the moon, stars, and mountains far away"""
    n, rows, r = 48, 40, 150.0
    me = D.meshes.new("Sky")
    v, colour = [], []
    stops = ((-0.15, (0.30, 0.12, 0.13)), (0.0, (0.95, 0.40, 0.17)), (0.05, (0.86, 0.32, 0.20)), (0.14, (0.50, 0.19, 0.27)), (0.30, (0.155, 0.095, 0.265)), (0.60, (0.035, 0.045, 0.165)), (1.0, (0.012, 0.018, 0.075)))
    for i in range(rows + 1):
        up = -0.15 + 1.15 * (i / rows) ** 1.5
        for k in range(n):
            a = 2 * math.pi * k / n
            c = math.sqrt(max(0, 1 - min(1, up) ** 2))
            v.append((r * c * math.cos(a), r * c * math.sin(a), r * up))
            for (ua, ca), (ub, cb) in zip(stops, stops[1:]):
                if up <= ub + 1e-6:
                    t = (up - ua) / (ub - ua)
                    col = np.array(ca) * (1 - t) + np.array(cb) * t
                    break
            warm = 0.62 + 0.38 * math.cos(a - math.radians(118))
            col = col * (0.45 + 0.75 * warm) + np.array((0.0, 0.01, 0.05)) * (1 - warm)
            colour += [*col, 1.0]
    f = [(i * n + (k + 1) % n, i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n) for i in range(rows) for k in range(n)]
    me.from_pydata(v, [], f)
    me.polygons.foreach_set("use_smooth", [True] * len(f))
    me.color_attributes.new("Shade", "FLOAT_COLOR", "POINT").data.foreach_set("color", colour)
    m = D.materials.new("Evening Sky")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out, em, mix, vc = (t.nodes.new(k) for k in ("ShaderNodeOutputMaterial", "ShaderNodeEmission", "ShaderNodeMix", "ShaderNodeVertexColor"))
    mix.data_type, mix.blend_type, mix.name, vc.layer_name = "RGBA", "MULTIPLY", "Colour", "Shade"
    mix.inputs[0].default_value = 1
    mix.inputs[6].default_value = (1, 1, 1, 1)
    t.links.new(vc.outputs["Color"], mix.inputs[7])
    t.links.new(mix.outputs[2], em.inputs["Color"])
    t.links.new(em.outputs[0], out.inputs["Surface"])
    me.materials.append(m)
    M["sky"] = m
    add("Sky", me, where)
    star = sample.material("Stars", (0, 0, 0), 1, glow=(0.8, 0.86, 1), strength=1.4, two=True)
    s = Shape()
    for _ in range(420):
        a, up = random.uniform(0, 6.283), random.uniform(0.2, 0.95)
        c = math.sqrt(1 - up * up)
        p = Vector((c * math.cos(a), c * math.sin(a), up)) * 146
        q = (-p).to_track_quat("Z", "Y").to_matrix()
        e, k = random.choice((0.10, 0.13, 0.13, 0.2)), len(s.v)
        s.v += [p + q @ Vector((x * e, y * e, 0)) for x, y in ((-1, 0), (0, -1), (1, 0), (0, 1))]
        s._face([k, k + 1, k + 2, k + 3], 0, False, [(0, 0)] * 4)
    add("Stars", s.mesh("Stars", star), where)
    moon = sample.material("Moon", (0, 0, 0), 1, glow=(1.0, 0.87, 0.66), strength=2.2)
    add("Moon", Shape().ball((0, 0, 0), 4.4, 0, 48, 24).mesh("Moon", moon), where, (-30, 118, 50))
    for k, (dist, tall, c) in enumerate(((118, 15, (0.33, 0.135, 0.155)), (92, 9.5, (0.155, 0.075, 0.125)))):
        n, v, f = 220, [], []
        for i in range(n):
            a = 2 * math.pi * i / n
            h = tall * (0.45 + 0.75 * abs(noise.fractal(Vector((math.cos(a) * 3.2, math.sin(a) * 3.2, k * 5)), 1.0, 2.0, 5))) * (0.55 + 0.45 * math.cos(a - 1.75))
            v += [(dist * math.cos(a), dist * math.sin(a), -2), (dist * math.cos(a), dist * math.sin(a), max(0.4, h))]
            j = (i + 1) % n
            f.append((i * 2, j * 2, j * 2 + 1, i * 2 + 1))
        me = D.meshes.new("Mountains.%d" % (k + 1))
        me.from_pydata(v, [], f)
        me.materials.append(sample.material("Mountains %d" % (k + 1), (0, 0, 0), 1, glow=c, strength=1.0, two=True))
        me.materials[0].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
        add(me.name, me, where)


def sea(where):
    n = 256
    y, x = np.mgrid[0:n, 0:n] / n * 2 * math.pi
    rng = np.random.default_rng(3)
    h = np.zeros((n, n))
    for _ in range(60):
        kx, ky = rng.integers(-9, 10), rng.integers(-9, 10)
        k = math.hypot(kx, ky)
        if k > 0:
            h += np.sin(kx * x + ky * y + rng.uniform(0, 6.28)) / k ** 1.15
    h /= np.abs(h).max()
    dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 5.5, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 5.5
    nor = np.dstack([-dx, dy, np.ones_like(dx)])
    nor /= np.linalg.norm(nor, axis=2)[..., None]
    waves = picture("waves", nor * 0.5 + 0.5, True)
    m = paint("Sea", (1, 1, 1), 0.22, spec=0.35)
    nt, b = m.node_tree, m.node_tree.nodes["Principled BSDF"].inputs
    t, nm = node(m, "ShaderNodeTexImage", image=waves), node(m, "ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.35
    nt.links.new(t.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b["Normal"])
    v, f, uv, colour, rings, sides = [], [], [], [], 46, 96
    for i in range(rings + 1):
        r = 150 * (i / rings) ** 2.2
        for k in range(sides):
            a = 2 * math.pi * k / sides
            x, y = r * math.cos(a), r * math.sin(a)
            v.append((x, y, 0))
            far = smooth(18, 120, r)
            near = 1 - smooth(8.5, 13.5, r)
            c = np.array((0.012, 0.060, 0.085)) * (1 - near) + np.array((0.03, 0.17, 0.17)) * near
            glow_ = np.array((0.62, 0.235, 0.14)) * (0.35 + 0.65 * max(0, math.cos(a - 1.9)))
            colour += [*(c * (1 - far) + glow_ * far * 0.9), 1.0]
    for i in range(rings):
        for k in range(sides):
            j = (k + 1) % sides
            f.append((i * sides + k, (i + 1) * sides + k, (i + 1) * sides + j, i * sides + j))
    me = D.meshes.new("Sea")
    me.from_pydata(v, [], f)
    me.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.float32([(v[i][0] / 5.5, v[i][1] / 5.5) for q in f for i in q]).ravel())
    me.polygons.foreach_set("use_smooth", [True] * len(f))
    me.color_attributes.new("Shade", "FLOAT_COLOR", "POINT").data.foreach_set("color", colour)
    me.materials.append(m)
    add("Sea", me, where)
    # foam around the island
    s = Shape()
    foam = sample.material("Foam", (0.62, 0.66, 0.70), 0.9)
    k = 0
    for i in range(220):
        a = 2 * math.pi * i / 220
        r = 15.0
        while r > 6 and height(r * math.cos(a), r * math.sin(a)) < -0.02:
            r -= 0.05
        w = 0.10 + 0.10 * noise.noise(Vector((math.cos(a) * 9, math.sin(a) * 9, 0)))
        for q in (r - 0.1, r + 0.12 + w):
            s.v.append(Vector((q * math.cos(a), q * math.sin(a), 0.012)))
    for i in range(220):
        j = (i + 1) % 220
        s._face([i * 2, i * 2 + 1, j * 2 + 1, j * 2], 0, True, [(0, 0)] * 4)
    add("Foam", s.mesh("Foam", foam), where)


# -- the dark in corners ---------------------------------------------------------------------------------------------
def finer(me, longest):
    b = bmesh.new()
    b.from_mesh(me)
    for _ in range(4):
        e = [x for x in b.edges if x.calc_length() > longest]
        if not e:
            break
        bmesh.ops.subdivide_edges(b, edges=e, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 4])
    b.to_mesh(me)
    b.free()


def shade_all(objects, rays=40, reach=2.6):
    """Every corner of every face: how much of what is around it is open"""
    rng = np.random.default_rng(1)
    dirs = []
    for i in range(rays):
        z = math.sqrt((i + 0.5) / rays)
        a = i * 2.39996
        dirs.append(Vector((math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)))

    def tris(o):
        o.data.calc_loop_triangles()
        w = o.matrix_world
        return [w @ v.co for v in o.data.vertices], [tuple(t.vertices) for t in o.data.loop_triangles]
    v, f = [], []
    for o in objects:
        if o not in LOOSE and o.type == "MESH":
            a, b = tris(o)
            n = len(v)
            v += a
            f += [(i + n, j + n, k + n) for i, j, k in b]
    world = BVHTree.FromPolygons(v, f)
    done = {}
    for o in objects:
        me = o.data
        if me in done:
            continue
        done[me] = 1
        own = BVHTree.FromPolygons(*tris(o)) if o in LOOSE else world
        w, turn = o.matrix_world, o.matrix_world.to_3x3().inverted().transposed()
        known, out = {}, np.ones((len(me.loops), 4), np.float32)
        tint = me.color_attributes.get("Tint")
        for p in me.polygons:
            tone = 1.0
            if tint is None:        # every plank and stone a little different
                tone = 0.90 + 0.2 * noise.cell(Vector((round(p.center.x * 2.3), round(p.center.y * 2.3), round(p.center.z * 2.3)))) * 0.5
            for li in p.loop_indices:
                l = me.loops[li]
                n = (turn @ l.normal).normalized()
                k = (l.vertex_index, round(n.x, 1), round(n.y, 1), round(n.z, 1))
                if k not in known:
                    at = w @ me.vertices[l.vertex_index].co
                    c = w @ p.center
                    start = at + (c - at) * 0.06 + n * 0.02
                    q = n.to_track_quat("Z", "Y").to_matrix() @ Matrix.Rotation(rng.uniform(0, 6.28), 3, "Z")
                    shut = 0.0
                    for d in dirs:
                        hit = own.ray_cast(start, q @ d, reach)
                        if hit[0] is not None:
                            shut += 1 - (hit[3] / reach) ** 0.7
                    known[k] = (1 - shut / rays) ** 1.7
                a = known[k]
                c = np.array(tint.data[l.vertex_index].color[:3]) if tint is not None else np.array((tone, tone, tone))
                out[li, :3] = c * (np.array((0.10, 0.075, 0.12)) + np.array((0.90, 0.925, 0.88)) * a)     # corners are dark, never black
        if tint is not None:
            me.color_attributes.remove(tint)
        s = me.color_attributes.new("Shade", "FLOAT_COLOR", "CORNER")
        s.data.foreach_set("color", out.ravel())
        me.color_attributes.active_color = s
        me.color_attributes.render_color_index = 0      # the one a saved file gets


def bend(bone, turn, front=0.0):
    """The bone's own angles for a turn seen from the front (radians), and one towards the front"""
    m = bone.bone.matrix_local.to_3x3()
    return (m.inverted() @ Matrix.Rotation(turn, 3, "Y") @ Matrix.Rotation(front, 3, "X") @ m).to_euler("XYZ")


def greet(rig):
    """The face, and two actions with the arms up"""
    black = sample.material("Eyes", (0.012, 0.012, 0.016), 0.2)
    s = Shape().ball((0.085, -0.178, 1.43), 0.034, 0, 10, 8).ball((-0.085, -0.178, 1.43), 0.034, 0, 10, 8)
    s.box((0.055, -0.205, 1.325), (0.105, 0.04, 0.035), 1, turn=Euler((0, 0.3, 0)).to_matrix()).box((-0.055, -0.205, 1.325), (0.105, 0.04, 0.035), 1, turn=Euler((0, -0.3, 0)).to_matrix())
    face = add("Hero Face", s.mesh("Hero Face", black, D.materials["Trousers"]), rig.users_collection[0])
    face.parent, face.parent_type, face.parent_bone = rig, "BONE", "head"
    C.view_layer.update()
    face.matrix_world = rig.matrix_world.copy()
    b, ad = rig.pose.bones, rig.animation_data
    D.actions.remove(D.actions["wave"])
    for name, frames, pose in (("wave", 48, lambda t: {"arm.R": bend(b["arm.R"], 2.25 + 0.38 * math.sin(t * 3)), "arm.L": bend(b["arm.L"], 0.1), "head": bend(b["head"], 0.12 * math.sin(t)), "body": bend(b["body"], -0.05)}),
                               ("dance", 32, lambda t: {"arm.R": bend(b["arm.R"], 1.75 + 0.6 * math.sin(t * 2)), "arm.L": bend(b["arm.L"], -1.75 + 0.6 * math.sin(t * 2)), "body": bend(b["body"], 0.16 * math.sin(t)), "head": bend(b["head"], -0.2 * math.sin(t)),
                                                       "leg.L": bend(b["leg.L"], -0.5 * max(0, math.sin(t))), "leg.R": bend(b["leg.R"], 0.5 * max(0, -math.sin(t))), "hips": None})):
        a = D.actions.new(name)
        a.use_fake_user = a.use_cyclic = True
        ad.action = a
        for f in range(0, frames + 1, 2):
            t = 2 * math.pi * f / frames
            values = pose(t)
            for x in b:
                x.rotation_euler = values.get(x.name) or (0, 0, 0)
                x.keyframe_insert("rotation_euler", frame=f + 1)
            b["hips"].location = (0, 0.07 * abs(math.sin(t)) if name == "dance" else 0, 0)
            b["hips"].keyframe_insert("location", frame=f + 1)
    ad.action = D.actions["idle"]


def build():
    land, town, play, lights, far = (collection(n) for n in ("Land", "Village", "Gameplay", "Lights", "Far"))
    mats()
    M["lamp"] = paint("Lamp Glass", (0.05, 0.05, 0.05), 0.2, glow=(1.0, 0.62, 0.22), strength=4)
    sky(far)
    sea(far)
    ground(land)
    lighthouse(town)
    house("Captain's House", -5.0, 2.6, 0.32, 3.0, 2.5, 3.1, M["plaster"], M["Teal"], town, 2)
    house("Inn", -1.3, 5.4, -0.10, 3.4, 2.7, 3.3, M["white"], M["Coral"], town, 2)
    house("Bakery", 2.2, 2.4, -0.28, 2.7, 2.3, 1.75, M["plaster"], M["Plum"], town)
    house("Boat House", 6.6, -1.4, -0.62, 2.7, 2.4, 1.7, M["wood"], M["Slate"], town, loose=True)
    house("Cottage", -6.6, -2.2, 0.62, 2.3, 2.1, 1.6, M["white"], M["Moss"], town, tall=1.15)
    pier(town)
    z = height(0, -3)
    s = Shape().lathe([(0.95, 0), (0.95, 0.34), (0.80, 0.38), (0.80, 0.22), (0.0001, 0.22)], 24, mat=0, smooth=False).lathe([(0.16, 0.2), (0.12, 0.85), (0.42, 0.98), (0.44, 1.05), (0.0001, 1.02)], 20, mat=0)
    add("Fountain", s.mesh("Fountain", M["stone"]), town, (0.2, -2.6, z - 0.03), solid=True, radius=1.0)
    posts = [(-2.3, -5.2, 0.5), (2.9, -5.0, 2.7), (-2.5, -0.4, 0.2), (3.2, -0.9, 2.4)]
    for i, (x, y, t) in enumerate(posts):
        post(town, "Lamp Post.%02d" % (i + 1), x, y, height(x, y) - 0.02, True, turn=t)
    post(town, "Lamp Post.05", 0.15, -14.7, 0.65, True, "Lantern Gold", 0.0)
    # rows of lanterns between houses and posts
    for i, (a, b, sag, n) in enumerate((((-3.75, 1.9, 4.4), (-2.3, -5.2, 3.25), 0.75, 11), ((-0.6, 3.9, 5.0), (3.0, -1.0, 3.2), 0.6, 9), ((-2.3, -5.2, 3.25), (2.9, -5.0, 3.25), 0.62, 9), ((2.9, -5.0, 3.25), (5.7, -2.2, 3.2), 0.4, 6), ((3.0, -1.0, 3.2), (2.9, -5.0, 3.25), 0.5, 7))):
        string(town, "Lanterns.%02d" % (i + 1), a, b, sag, n)
    for i, (x, y) in enumerate(((-2.3, -5.2), (2.9, -5.0), (3.0, -1.0))):
        s = Shape().lathe([(0.065, 0), (0.045, 3.35 - height(x, y))], 8, mat=0).ball((0, 0, 3.35 - height(x, y)), 0.075, 1, 10, 6)
        add("Pole.%02d" % (i + 1), s.mesh("Pole.%02d" % (i + 1), M["dark"], M["Lantern Gold"]), town, (x + 0.02, y + 0.12, height(x, y)))
    boat("Red Boat", 3.6, -11.6, 1.25, M["red"], town, True, 1.15)
    boat("Blue Boat", -2.2, -12.9, 1.9, M["Slate"], town, False, 0.95)
    fir, birch = tree_meshes()
    made, taken = 0, [(x, y, r + 0.45) for x, y, r, _ in PADS] + [(x, y, 0.8) for x, y, _ in posts]
    for _ in range(900):
        x, y = random.uniform(-10.5, 10.5), random.uniform(-8.5, 10.5)
        zz = height(x, y)
        e = max(abs(height(x + 0.4, y) - zz), abs(height(x, y + 0.4) - zz), abs(height(x - 0.4, y) - zz), abs(height(x, y - 0.4) - zz))
        if zz < 0.75 or e > 0.35 or any(math.hypot(x - a, y - b) < r for a, b, r in taken) or (abs(x - 0.7) < (2.9 if y < -4 else 1.6) and y < 1):
            continue
        made += 1
        taken.append((x, y, 1.05))
        k = random.uniform(0.75, 1.25)
        o = add("Tree.%02d" % made, birch if random.random() < 0.36 else fir, land, (x, y, zz - 0.04), (0, 0, random.uniform(0, 6.28)), (k, k, k * random.uniform(0.95, 1.25)), solid=True, radius=0.3)
        if made >= 34:
            break
    stone = Shape().ball((0, 0, 0), 0.5, 0, 14, 9)
    for v in stone.v:
        v *= 1 + 0.4 * noise.noise(v * 2.1)
    stone = stone.mesh("Boulder", M["stone"])
    for i in range(64):
        a = random.uniform(0, 6.28)
        r = 14.0
        while r > 6 and height(r * math.cos(a), r * math.sin(a)) < -0.35:
            r -= 0.1
        r += random.uniform(-0.4, 0.5)
        if abs(r * math.cos(a) - 0.9) < 1.8 and math.sin(a) < 0:
            continue
        add("Boulder.%02d" % (i + 1), stone, land, (r * math.cos(a), r * math.sin(a), -0.1), (random.uniform(0, 6),) * 3, [random.uniform(0.45, 1.15) for _ in range(3)])

    sample.height = lambda x, y: height(x, y)
    sample.hero(play)
    hero = D.objects["Hero"]
    hero.location, hero.scale, hero.rotation_euler.z = (0.75, -5.0, height(0.75, -5.0)), (0.82,) * 3, 0.25
    C.view_layer.update()
    greet(hero)

    # -- game data: where the hero starts, what he collects, how high the ground is
    start = add("Start", None, play, (1.0, -13.3, 0.66), kind="start")
    start.empty_display_type = "SINGLE_ARROW"
    coin = Shape().lathe([(0.05, -0.17), (0.15, -0.14), (0.19, 0.0), (0.15, 0.14), (0.05, 0.17)], 14, mat=0).lathe([(0.07, 0.16), (0.07, 0.22)], 8, mat=1, smooth=False).lathe([(0.07, -0.22), (0.07, -0.16)], 8, mat=1, smooth=False)
    coin = add("Coin Model", coin.mesh("Coin", sample.material("Coin Light", (0.6, 0.29, 0.06), 0.6, glow=(1.0, 0.48, 0.10), strength=1.0), sample.material("Coin Iron", (0.06, 0.06, 0.08), 0.5, 0.6)), play, (0, 0, -9))
    coin.hide_set(True)
    coin.hide_render = True
    for i, (x, y) in enumerate(((0.55, -7.2), (1.9, -6.2), (2.3, -3.6), (1.6, -1.2), (-0.4, -0.7), (-1.6, -2.0), (-1.6, -3.9), (-0.7, -5.3), (2.6, -7.6), (0.8, -9.6), (0.9, -11.0), (0.9, -12.6))):
        z = 0.66 if y < -9 else height(x, y)
        c = add("Coin.%02d" % (i + 1), None, play, (x, y, z + 0.62), kind="coin", value=1)
        c.empty_display_type, c.empty_display_size = "SPHERE", 0.2
    coin["follows"] = True          # what he has collected floats behind him
    C.scene["things"], C.scene["won"] = "lanterns", "All the lanterns!"
    C.scene["game_view"] = [6.4, 3.3, 1.5]      # the game's camera: so far behind him, above him, and what it looks at above his feet
    n, side = 65, 24.0
    C.scene["ground"] = [round(max(height(-side / 2 + side * i / (n - 1), -side / 2 + side * k / (n - 1)), -1.0), 3) for k in range(n) for i in range(n)]
    C.scene["ground_size"] = [n, side]

    # -- light
    w = D.worlds.new("Dusk") if C.scene.world is None else C.scene.world
    C.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.36, 0.34, 0.62, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.42

    def light(name, kind, energy, colour, place, to=None, soft=0.25):
        d = D.lights.new(name, kind)
        d.energy, d.color, d.use_shadow = energy, colour, False
        if kind == "SUN":
            d.angle = 0.0
        else:
            d.shadow_soft_size = soft
        o = add(name, d, lights, place)
        if to is not None:
            o.rotation_euler = (Vector(to) - Vector(place)).to_track_quat("-Z", "Y").to_euler()
        return o
    light("Evening Sun", "SUN", 5.2, (1.0, 0.47, 0.20), (-14, -8, 6.5), (0, 0, 0.6))
    light("Sky Light", "SUN", 0.9, (0.36, 0.46, 1.0), (14, -2, 9), (0, 0, 0))
    light("Lamp Square", "POINT", 95, (1.0, 0.50, 0.18), (0.3, -4.6, 2.9))
    light("Lamp Inn", "POINT", 85, (1.0, 0.48, 0.17), (-1.4, 2.6, 3.9))
    light("Lamp Pier", "POINT", 55, (1.0, 0.50, 0.18), (0.6, -14.2, 2.3))
    light("Lamp Cottage", "POINT", 45, (1.0, 0.46, 0.16), (-4.4, -3.4, 2.5))
    light("Lamp Boats", "POINT", 50, (1.0, 0.42, 0.18), (4.8, -4.6, 2.6))
    light("Lamp Tower", "POINT", 130, (1.0, 0.70, 0.36), (5.2, 6.4, height(5.2, 6.6) + 9.2))
    cam = D.cameras.new("Camera")
    cam.lens, cam.clip_end = 38, 400
    o = add("Camera", cam, lights, (-8.5, -29.0, 8.2))
    o.rotation_euler = (Vector((0.4, -1.0, 3.7)) - o.location).to_track_quat("-Z", "Y").to_euler()
    C.scene.camera = o
    C.scene["title"] = "Lantern Harbour"
    C.scene.view_settings.view_transform, C.scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
    C.view_layer.update()
    real = [o for o in D.objects if o.type == "MESH" and o.name not in ("Sky", "Stars", "Moon", "Sea", "Foam", "Beam") and not o.name.startswith(("Mountains", "Glow", "Hero", "Coin"))]
    for me in {o.data for o in real}:
        if me.name.startswith(("Pier", "Crates", "Fountain", "Captain", "Inn", "Bakery", "Boat House", "Cottage", "Lighthouse", "Lamp Post")):
            finer(me, 0.55)
    LOOSE.update(o for o in real if o.name.startswith("Lanterns"))
    shade_all(real)


def night():
    """Later: the sun is gone"""
    o = D.objects
    o["Evening Sun"].data.energy, o["Evening Sun"].data.color = 0.55, (0.35, 0.45, 1.0)
    w = C.scene.world.node_tree.nodes["Background"].inputs
    w[0].default_value, w[1].default_value = (0.10, 0.13, 0.34, 1), 0.35
    D.materials["Evening Sky"].node_tree.nodes["Colour"].inputs[6].default_value = (0.10, 0.16, 0.40, 1)
    for m, k in (("Mountains 1", 0.10), ("Mountains 2", 0.07), ("Foam", None)):
        if k:
            D.materials[m].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = k


if __name__ == "__main__":
    import check_files
    import gmblender_link
    sample.build = build
    sample.setup()
    C.scene.frame_end = 240
    sample.forget_paths()
    out = []
    if "--picture" in sys.argv:
        if "--night" in sys.argv:
            night()
        s = C.scene
        s.render.engine = "BLENDER_EEVEE"
        s.render.resolution_x, s.render.resolution_y = (960, 1080) if "--half" in sys.argv else (1920, 1080)
        s.render.filepath = sys.argv[sys.argv.index("--picture") + 1]
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "samples", "harbour.blend"), compress=True)
        path, warnings = gmblender_link.export.save(C, os.path.join(ROOT, "source", "GMBlender_gml", "datafiles", "harbour"))
        print("harbour:", os.path.getsize(path), warnings)
        bad = check_files.check([os.path.join(ROOT, "samples", "harbour.blend"), path, os.path.splitext(path)[0] + ".json"])
        print("harbour:", "FAILED, paths of this computer in the files: %s" % bad if bad else "no paths of this computer in the files")
    print("meshes:", len(D.meshes), "triangles:", sum(len(m.loop_triangles) for m in D.meshes), "objects:", len(D.objects))
    sys.stdout.flush()
