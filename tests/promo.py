# SPDX-License-Identifier: GPL-3.0-or-later
"""Films Blender beside the running game, one clip for each thing the live link does. A script edits samples/harbour.blend in a Blender with a window; the
left half is Blender's own window, the right half comes from the game, which knows of the change only through the link.

    blender --factory-startup -p 0 0 825 928 --python tests/promo.py -- 47800

Start the demo with GMBLENDER_TEST=1 beside it. GMBLENDER_CLIP: move, paint, light, shape, animate, add or look. GMBLENDER_FILM: the folder for the pictures.
GMBLENDER_EVERY: only every so many pictures. GMBLENDER_GAME: the folder where the game saves files. GMBLENDER_RATE: pictures for a second."""
import math
import os
import sys
import time
import traceback

import bpy
import numpy as np
from mathutils import Euler, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bench import C, D, PORT, addon, ask, heard, session, wait  # noqa: E402
from film import ease, hop, select, view_area  # noqa: E402

CLIP = os.environ.get("GMBLENDER_CLIP", "move")
FILM = os.environ.get("GMBLENDER_FILM", "film")
GAME = os.path.join(os.environ["GMBLENDER_GAME"], "gmblender_film.raw")
EVERY, RATE = int(os.environ.get("GMBLENDER_EVERY", "1")), int(os.environ.get("GMBLENDER_RATE", "30"))
W, H = 960, 1080        # half of the picture
FINE = 2                # the game's picture is so many times larger, and made smaller
was = {}


def around(t, *points):
    """(second, value) pairs: the value at t, going smoothly from one to the next"""
    for (ta, a), (tb, b) in zip(points, points[1:]):
        if t <= tb:
            k = ease(t, ta, tb)
            return [x + (y - x) * k for x, y in zip(a, b)] if isinstance(a, (tuple, list)) else a + (b - a) * k
    return points[-1][1]


def look(at, away, turn, up):
    r3d = view_area()[1].spaces.active.region_3d
    r3d.view_location, r3d.view_distance = Vector(at), away
    r3d.view_rotation = Euler((math.radians(90 - up), 0, math.radians(turn)), "XYZ").to_quaternion()


def colour_of(material):
    return D.materials[material].node_tree.nodes["Colour"].inputs[6]


def base(material):
    return D.materials[material].node_tree.nodes["Principled BSDF"].inputs


def keep(*names):
    for n in names:
        o = D.objects[n]
        was[n] = (o.location.copy(), o.rotation_euler.copy(), o.scale.copy())


def night(k):
    """0: evening, 1: night"""
    sun, w = D.objects["Evening Sun"].data, C.scene.world.node_tree.nodes["Background"].inputs
    sun.energy = 5.2 + (0.5 - 5.2) * k
    sun.color = [a + (b - a) * k for a, b in zip((1.0, 0.47, 0.20), (0.35, 0.45, 1.0))]
    w[0].default_value = [a + (b - a) * k for a, b in zip((0.36, 0.34, 0.62, 1), (0.10, 0.13, 0.34, 1))]
    w[1].default_value = 0.42 + (0.35 - 0.42) * k
    colour_of("Evening Sky").default_value = [1 + (b - 1) * k for b in (0.10, 0.16, 0.40, 1)]
    for m, b in (("Mountains 1", 0.10), ("Mountains 2", 0.07)):
        base(m)["Emission Strength"].default_value = 1 + (b - 1) * k


# -- the clips: seconds, what is done before, what happens at second t -------------------------------------------------
def move_before():
    keep("Boat House", "Lighthouse")
    to = was["Boat House"][0] + Vector((-11.0, -4.4, 0))        # nothing grows where the house will stand
    for o in [o for o in D.objects if o.name.startswith("Tree") and (o.location.xy - to.xy).length < 2.7]:
        D.objects.remove(o)


def move(t):
    look((0.5, -1.6, 2.5 + 1.9 * ease(t, 3.8, 6)), around(t, (0, 18.5), (3.4, 19.5), (6.5, 24)), -16 + 2.6 * t, 14)
    o, (p, r, _) = D.objects["Boat House"], was["Boat House"]
    if t < 4.0:
        select("Boat House")
    k = ease(t, 0.0, 3.2)
    o.location = p + Vector((-11.0 * k, -4.4 * k, 4.6 * math.sin(math.pi * k) ** 0.8 + (0.75 - p.z + 0.05) * k))
    o.rotation_euler = (r[0], r[1] + 0.16 * math.sin(2 * math.pi * k), r[2] + 1.15 * k)
    if t >= 4.0:
        select("Lighthouse")
        k = hop(max(0.0, (t - 4.2) / 1.5))
        D.objects["Lighthouse"].scale = (1 + 0.22 * k, 1 + 0.22 * k, 1 + 0.55 * k)


def paint_before():
    was["roofs"] = {m: tuple(colour_of("Roof " + m).default_value) for m in ("Coral", "Teal", "Plum", "Slate", "Moss")}
    was["red"] = tuple(colour_of("Red Paint").default_value)


def paint(t):
    look(around(t, (0, (-2.4, 2.0, 3.0)), (4.6, (-1.0, 2.0, 3.2)), (7.0, (1.8, 2.0, 5.2))), around(t, (0, 16.5), (4.6, 17), (7, 21)), around(t, (0, 14), (8.5, -10)), 14)
    new = (("Teal", (0.72, 0.36, 0.035)), ("Coral", (0.02, 0.24, 0.62)), ("Moss", (0.62, 0.05, 0.16)), ("Plum", (0.03, 0.38, 0.30)), ("Slate", (0.55, 0.12, 0.03)))
    names = {"Teal": "Captain's House", "Coral": "Inn", "Moss": "Cottage", "Plum": "Bakery", "Slate": "Boat House"}
    for i, (m, c) in enumerate(new):
        at = 0.1 + i * 0.85
        k = ease(t, at, at + 0.7)
        colour_of("Roof " + m).default_value = [a + (b - a) * k for a, b in zip(was["roofs"][m], (*c, 1))]
        if t >= at:
            select(names[m])
    if t > 4.6:
        select("Lighthouse")
        colour_of("Red Paint").default_value = around(t, (4.7, was["red"]), (5.5, (0.02, 0.22, 0.42, 1)), (5.8, (0.02, 0.22, 0.42, 1)), (6.7, (0.90, 0.52, 0.14, 1)))
        base("Red Paint")["Metallic"].default_value = ease(t, 5.9, 6.8)
        base("Red Paint")["Roughness"].default_value = 0.5 - 0.22 * ease(t, 5.9, 6.8)


def light(t):
    look((0.5, -1.8, 2.9), 20.5 - 1.6 * ease(t, 0, 8), -20 + 2.4 * t, 12)
    select("Evening Sun")
    k = ease(t, 0.1, 4.2)
    night(k)
    e, u = was["sun"], ease(t, 0.1, 4.2)
    D.objects["Evening Sun"].rotation_euler = (e[0], e[1], e[2] + 1.5 * u)
    base("Window")["Emission Strength"].default_value = 0.12 + 2.2 * ease(t, 2.6, 3.6)
    for i, (n, e) in enumerate(was["lamps"].items()):       # one lamp after the other
        D.lights[n].energy = e * (0.06 + 1.75 * hop(max(0.0, (t - 2.4 - i * 0.42) / 0.8)))


def light_before():
    was["sun"] = D.objects["Evening Sun"].rotation_euler.copy()
    was["lamps"] = {x.name: x.energy for x in D.lights if x.name.startswith("Lamp")}


def shape_before():
    me = D.objects["Island"].data
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    was["island"] = a.reshape(-1, 3)
    was["on it"] = [(o, o.location.copy()) for o in D.objects if o.parent is None and o.name.startswith(("Tree.", "Lighthouse", "Cottage", "Captain", "Inn", "Bakery"))]


def raised(x, y, t):
    """The new ground: a peak under the lighthouse, a ridge behind the cottage, a hill in front"""
    up = 3.6 * hop(max(0.0, (t - 0.2) / 2.2)) * np.exp(-((x - 5.2) ** 2 + (y - 6.6) ** 2) / 11.0)
    ridge = 2.5 * hop(max(0.0, (t - 2.5) / 1.9)) * np.exp(-((x + 8.0) ** 2 + (y - 2.5) ** 2 * 0.35) / 2.6)
    hill = 1.9 * hop(max(0.0, (t - 4.6) / 1.8)) * np.exp(-((x + 3.9) ** 2 + (y + 6.6) ** 2) / 3.4)
    return up + ridge + hill


def shape(t):
    look((-0.2, -1.4, 3.3), 21, around(t, (0, 20), (8, -16)), around(t, (0, 14), (4.5, 24), (8, 16)))
    select("Island")
    a = was["island"].copy()
    a[:, 2] += raised(a[:, 0], a[:, 1], t) * np.clip((a[:, 2] + 1.45) / 0.8, 0, 1)
    me = D.objects["Island"].data
    me.vertices.foreach_set("co", a.ravel())
    me.update()
    for o, p in was["on it"]:
        o.location = (p[0], p[1], p[2] + float(raised(p[0], p[1], t)))
    D.objects["Island"].show_wire = D.objects["Island"].show_all_edges = t < 7.0


def animate_before():
    s = view_area()[1].spaces.active.overlay
    s.show_bones = True
    keep("Hero")
    o = D.objects["Hero"]
    o.show_in_front = True
    o.data.display_type = "OCTAHEDRAL"
    select("Hero")
    bpy.ops.object.mode_set(mode="POSE")


def animate(t):
    """He walks up from the pier, stops, waves and dances: three actions, one after the other"""
    o, (p, r, _) = D.objects["Hero"], was["Hero"]
    walk = min(t, 4.0) / 4.0
    x, y = 0.95 - 0.5 * walk, -9.2 + 4.0 * walk
    ground = was["ground"]
    o.location = (x, y, ground(x, y))
    o.rotation_euler = (0, 0, math.pi - 0.12 + (0.12 + 0.35 - math.pi) * ease(t, 4.0, 4.7))
    look(around(t, (0, (0.95, -9.0, 1.6)), (4.2, (0.45, -5.2, 1.7)), (9, (0.45, -5.2, 1.62))), around(t, (0, 6.4), (4.6, 3.1), (9, 2.7)), around(t, (0, -24), (4.6, 16), (9, 2)), 9)
    ad = o.animation_data
    if t < 4.0:
        ad.action = D.actions["walk"]
        was["frame"] = 1 + (t * 24 * 1.25) % 24
    elif t < 6.4:
        ad.action = D.actions["wave"]
        was["frame"] = 1 + ((t - 4.0) * 24) % 48
    else:
        ad.action = D.actions["dance"]
        was["frame"] = 1 + ((t - 6.4) * 24 * 1.15) % 32


def balloon():
    """The mesh of the hot-air balloons, made when the first one is added"""
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    sys.argv += ["--", os.path.join(HERE, "..")] if "--" not in sys.argv else []
    import make_sample as sample
    s = sample.Shape()
    n, sides = 18, 24
    rim = [(max(0.001, 1.0 * math.sin(math.pi * min(1, 0.10 + 0.90 * k / n)) ** (0.72 if k > n * 0.45 else 1.15)), 1.0 + 2.35 * k / n) for k in range(n + 1)]
    k0 = len(s.v)
    for r, z in rim:
        for i in range(sides):
            a = 2 * math.pi * i / sides
            rr = r * (1 + 0.03 * abs(math.sin(a * 6)))
            s.v.append(Vector((rr * math.cos(a), rr * math.sin(a), z)))
    for k in range(n):
        for i in range(sides):
            j = (i + 1) % sides
            s._face([k0 + k * sides + i, k0 + k * sides + j, k0 + (k + 1) * sides + j, k0 + (k + 1) * sides + i], (i // 4) % 2, True, [(0, 0)] * 4)
    s.box((0, 0, 0.22), (0.44, 0.44, 0.34), 2, 1.12)
    s.box((0, 0, 0.42), (0.54, 0.54, 0.06), 2)
    for i in range(4):
        a = math.pi / 4 + math.pi / 2 * i
        p, q = Vector((0.31 * math.cos(a), 0.31 * math.sin(a), 0.42)), Vector((0.36 * math.cos(a), 0.36 * math.sin(a), 1.05))
        s.box((p + q) / 2, (0.02, 0.02, (q - p).length), 2, turn=(q - p).to_track_quat("Z", "Y").to_matrix())
    s.ball((0, 0, 0.72), 0.09, 3, 10, 7)
    red = sample.material("Balloon Red", (0.72, 0.10, 0.05), 0.6, glow=(1.0, 0.16, 0.04), strength=0.22)
    cream = sample.material("Balloon Cream", (0.85, 0.68, 0.42), 0.6, glow=(1.0, 0.52, 0.18), strength=0.30)
    return s.mesh("Balloon", red, cream, sample.material("Basket", (0.26, 0.13, 0.055), 0.9), sample.material("Flame", (0, 0, 0), 1, glow=(1.0, 0.45, 0.10), strength=6))


def add(t):
    look(around(t, (0, (0.4, -5.0, 3.6)), (2.4, (0.4, -3, 4.2)), (8.5, (0.4, -1, 6.4))), around(t, (0, 15), (2.4, 19), (8.5, 30)), around(t, (0, 12), (8.5, -24)), 10)
    made = was.setdefault("made", [])
    due = 1 if t < 2.2 else min(28, 1 + int((t - 2.2) / 0.11))
    while len(made) < due:
        if not made:
            was["balloon"] = balloon()
        o = D.objects.new("Balloon.%02d" % (len(made) + 1), was["balloon"])
        C.scene.collection.objects.link(o)
        i = len(made)
        a, r = i * 2.39996, 0 if i == 0 else 5.0 + 1.9 * math.sqrt(i)
        made.append((o, t, Vector((0.4 + r * math.cos(a), -4.6 + (r * math.sin(a) if i else 0) + (6 if i else 0), 1.6 if i == 0 else 4.5 + 6.5 * abs(noise.noise(Vector((i * 1.7, 0, 0)))) * 2)), 1.0 if i == 0 else 0.55 + 0.45 * ((i * 7) % 10) / 10))
    for i, (o, since, p, size) in enumerate(made):
        k = hop((t - since) / 1.3 + 0.02)
        o.scale = (size * max(k, 0.01),) * 3
        o.location = p + Vector((0.25 * math.sin(t * 0.8 + i), 0.2 * math.cos(t * 0.7 + i * 2), (t - since) * (0.55 if i == 0 else 0.35)))
        o.rotation_euler = (0.05 * math.sin(t + i), 0.05 * math.cos(t * 1.1 + i), t * 0.25 + i)
    select(made[-1][0].name)


PICKED = ("Lighthouse", "Inn", "Fountain", "Red Boat", "Cottage", "Boat House")


def look_around(t):
    look((0.4, -1.4, 3.4), around(t, (0, 17.5), (4.5, 22.5), (9, 18.5)), around(t, (0, 34), (9, -46)), around(t, (0, 12), (4.5, 24), (9, 10)))
    i = min(len(PICKED) - 1, int(t / 1.45))
    if was.get("picked") != i:
        was["picked"] = i
        ask(["select", PICKED[i]])          # the game chooses it, as after a click: Blender hears of it through the link
        wait(lambda: C.view_layer.objects.active is not None and C.view_layer.objects.active.name == PICKED[i], 5)
    was["ring"] = PICKED[i]


CLIPS = {"move": (7.5, move_before, move), "paint": (8.0, paint_before, paint), "light": (8.5, light_before, light), "shape": (8.0, shape_before, shape),
         "animate": (9.0, animate_before, animate), "add": (8.5, None, add), "look": (8.7, None, look_around)}


def prepare():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "..", "samples", "harbour.blend"), load_ui=False)
    yield 1.0
    w, area = view_area()
    for a in [a for a in w.screen.areas if a.type != "VIEW_3D"]:
        with C.temp_override(window=w, area=a):
            bpy.ops.screen.area_close()
        yield 0.2
    w.screen.show_statusbar = False
    yield 0.6
    w, area = view_area()
    s = area.spaces.active
    s.shading.type = "RENDERED"
    s.shading.use_scene_lights_render = s.shading.use_scene_world_render = True
    s.lens, s.clip_start, s.clip_end = 50, 0.1, 500
    s.show_region_ui = False
    s.show_gizmo_object_translate = True
    o = s.overlay
    o.show_floor = o.show_axis_x = o.show_axis_y = o.show_cursor = o.show_bones = o.show_extras = o.show_relationship_lines = o.show_text = False
    o.wireframe_opacity = 0.35
    s.region_3d.view_perspective = "PERSP"
    C.scene.eevee.taa_samples = 16
    g, (n, side) = list(C.scene["ground"]), C.scene["ground_size"]
    n = int(n)

    def ground(x, y):
        if y < -8.9:
            return 0.66
        fx, fy = (x / side + 0.5) * (n - 1), (y / side + 0.5) * (n - 1)
        i, k = int(fx), int(fy)
        u, v = fx - i, fy - k
        z = (g[k * n + i] * (1 - u) + g[k * n + i + 1] * u) * (1 - v) + (g[(k + 1) * n + i] * (1 - u) + g[(k + 1) * n + i + 1] * u) * v
        return max(z, 0.66) if y < -8 else z
    was["ground"] = ground
    select()


def window_picture(path):
    w, area = view_area()
    with C.temp_override(window=w, area=area, region=next(r for r in area.regions if r.type == "WINDOW")):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=16)
        bpy.ops.screen.screenshot(filepath=path, check_existing=False)


def steps():
    os.makedirs(FILM, exist_ok=True)
    yield 1.0
    yield from prepare()
    s = addon.start(PORT, False, "246810", None, lambda _t: None)
    if s is None:
        raise RuntimeError(addon.problem)
    session.listeners.append(heard)
    if not wait(lambda: any(g.ready for g in s.link.games), 300):
        raise RuntimeError("no game")
    seconds, before, now = CLIPS[CLIP]
    if before:
        before()
    was["frame"] = None
    now(0)
    shot = os.path.join(FILM, "blender.png")
    for _ in range(6):             # the materials are made ready
        window_picture(shot)
        yield 0.5
    began = time.monotonic()
    for n in range(0, round(RATE * seconds), EVERY):
        t = n / RATE
        was["frame"] = None
        now(t)
        f = was["frame"] or 1 + (t * 24) % 239
        C.scene.frame_set(int(f), subframe=f % 1)
        C.view_layer.update()
        window_picture(shot)
        w, area = view_area()
        r = next(r for r in area.regions if r.type == "WINDOW")
        # as many of Blender's pixels as the window is high, with the middle of the 3D view in the middle: cut to the window afterwards
        k = H * FINE / w.height
        far = max(r.y + r.height / 2, w.height - r.y - r.height / 2)
        gw, gh = W * FINE, 2 * round(far * k)
        ask(["film", gw, gh, "gmblender_film.raw", gh / (r.height * k), was.get("ring", "")])
        os.replace(GAME, os.path.join(FILM, "%04d.raw" % n))
        os.replace(shot, os.path.join(FILM, "%04d.png" % n))
        with open(os.path.join(FILM, "%04d.txt" % n), "w") as f:
            f.write("%d %d %d %d" % (gw, gh, round((w.height - r.y - r.height / 2) * k), H * FINE))
        if n % 30 == 0:
            print("picture", n, "%.0f s, window %d x %d, 3D view %d x %d at %d, %d" % (time.monotonic() - began, w.width, w.height, r.width, r.height, r.x, r.y), flush=True)
        yield 0.001
    ask(what="end")
    print("film done", flush=True)


def main():
    run = steps()

    def tick():
        try:
            return next(run)
        except StopIteration:
            pass
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
        addon.stop()
        os._exit(0)
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


C.preferences.view.show_splash = False
main()
