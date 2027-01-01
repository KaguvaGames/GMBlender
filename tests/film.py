# SPDX-License-Identifier: GPL-3.0-or-later
"""Films Blender and the running game side by side. A script edits samples/island.blend in a Blender with a window; after every step the picture on the left is
Blender's own window, and the one on the right comes from the game, which knows of the change only through the link.

    blender --factory-startup -p 0 0 960 1080 --python tests/film.py -- 47800

Start the demo with GMBLENDER_TEST=1 beside it. GMBLENDER_FILM: the folder for the pictures. GMBLENDER_EVERY: only every so many pictures, for a look.
GMBLENDER_PYTHON: a Python with Pillow, which puts the two together."""
import math
import os
import struct
import subprocess
import sys
import time
import traceback

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402
from bench import C, D, PORT, addon, ask, heard, session, wait  # noqa: E402

FILM = os.environ.get("GMBLENDER_FILM", "film")
# where the demo saves its files (on Windows)
GAME = os.path.join(os.environ.get("LOCALAPPDATA", ""), "GMBlender", "gmblender_film.raw")
EVERY = int(os.environ.get("GMBLENDER_EVERY", "1"))
FPS, SECONDS = 30, 27
was = {}


def ease(t, a, b):
    v = max(0.0, min(1.0, (t - a) / (b - a)))
    return v * v * (3 - 2 * v)


def hop(v):
    """0 to 1, a little too far, and back"""
    return 0.0 if v <= 0 else 1 - math.exp(-6 * v) * math.cos(9 * v)


def view_area():
    w = C.window_manager.windows[0]
    return w, next(a for a in w.screen.areas if a.type == "VIEW_3D")


def select(*names):
    if was.get("selected") == names:
        return
    was["selected"] = names
    for o in C.view_layer.objects:
        o.select_set(o.name in names)
    C.view_layer.objects.active = D.objects[names[0]] if names else None


def prepare():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "..", "samples", "island.blend"), load_ui=False)
    yield 1.0
    w, area = view_area()
    with C.temp_override(window=w, area=area):
        bpy.ops.screen.screen_full_area(use_hide_panels=False)
    yield 0.6
    w, area = view_area()
    s = area.spaces.active
    s.shading.type = "RENDERED"
    s.shading.use_scene_lights_render = s.shading.use_scene_world_render = True
    s.lens, s.clip_start, s.clip_end = 40, 0.1, 400
    s.show_region_ui = False
    s.show_gizmo_object_translate = True
    o = s.overlay
    o.show_floor = o.show_axis_x = o.show_axis_y = o.show_cursor = o.show_bones = o.show_extras = o.show_relationship_lines = o.show_text = False
    s.region_3d.view_perspective = "PERSP"
    for light in D.lights:
        light.use_shadow = False                    # the game draws none
    for name in ("House", "Windmill", "Sails", "Sun", "Hero", "Slime"):
        x = D.objects[name]
        was[name] = (x.location.copy(), x.rotation_euler.copy(), x.scale.copy())
    ground = D.objects["Ground"].data
    n = len(ground.vertices)
    a = np.empty(n * 3, np.float32)
    ground.vertices.foreach_get("co", a)
    was["ground"] = a.reshape(n, 3)
    was["pines"] = [(x, x.location.copy(), x.scale.copy()) for x in D.objects if x.name.startswith(("Pine.", "Rock.", "Coin."))]
    was["sun"] = (D.objects["Sun"].data.energy, tuple(D.objects["Sun"].data.color))
    back = C.scene.world.node_tree.nodes["Background"].inputs
    was["sky"] = (tuple(back[0].default_value), back[1].default_value)
    for m in ("Roof", "Window"):
        i = D.materials[m].node_tree.nodes["Principled BSDF"].inputs
        was[m] = (tuple(i["Base Color"].default_value), i["Emission Strength"].default_value)
    # what is added later: a toy head and its small copies
    with C.temp_override(window=w, area=area):
        bpy.ops.mesh.primitive_monkey_add(location=(0, 0, -30))
    head = C.view_layer.objects.active
    head.name = head.data.name = "Toy Head"
    head.data.shade_smooth()
    head.data.materials.append(bench.material("Toy", (0.95, 0.16, 0.03), Roughness=0.3))
    was["copies"] = []
    for i in range(12):
        c = D.objects.new("Copy.%02d" % (i + 1), head.data)
        C.scene.collection.objects.link(c)
        c.location = (0, 0, -30)
        was["copies"].append(c)
    select()


PLACE = Vector((0.6, -1.9, 0.0))


def hill(x, y, amount):
    return amount * 5.2 * np.exp(-((x + 1.0) ** 2 + (y - 7.0) ** 2) / 9.0)


def scene(t):
    """The scene at that second, and the words under it"""
    o = D.objects
    # the view
    turned = -28 + 10 * ease(t, 0, 7) + 26 * ease(t, 7, 17) - 34 * ease(t, 16, 26)
    r3d = view_area()[1].spaces.active.region_3d
    r3d.view_location = Vector((1.6, -1.2, 1.6)) + Vector((-3.6, 1.6, 0.8)) * ease(t, 4.6, 5.6) * (1 - ease(t, 6.8, 7.8)) + Vector((-1.5, 2.2, 1.0)) * ease(t, 9.5, 11) * (1 - ease(t, 13.5, 15))
    r3d.view_distance = 21 - 4 * ease(t, 0, 3) + 2.5 * ease(t, 4.6, 5.6) - 3 * ease(t, 6.8, 7.8) + 6 * ease(t, 9.5, 11.3) - 7.5 * ease(t, 13.4, 14.6) + 7 * ease(t, 21.5, 26)
    r3d.view_rotation = Euler((math.radians(64), 0, math.radians(turned)), "XYZ").to_quaternion()
    o["Sails"].rotation_euler = (was["Sails"][1][0], was["Sails"][1][1] + t * 1.3, was["Sails"][1][2])
    words = ("One scene, two programs", "")
    if t > 1.6:
        select("House")
        a, b = ease(t, 1.8, 3.4), ease(t, 3.5, 4.6)
        h = o["House"]
        p, r, _ = was["House"]
        h.location = p + Vector((-4.6 * a + 4.6 * b, 1.4 * a - 1.4 * b, 1.6 * math.sin(math.pi * a) + 1.6 * math.sin(math.pi * b)))
        h.rotation_euler = (r[0], r[1], r[2] + 0.9 * a - 0.55 * b)
        words = ("Move it", "Object: House")
    if t > 4.8:
        select("Windmill")
        h = o["Windmill"]
        k = 1 + 0.75 * hop(ease(t, 5.0, 6.4) * 1.0) * (t > 5.0)
        h.scale = was["Windmill"][2] * k
        words = ("Scale it", "Object: Windmill")
    if t > 7:
        select("House")
        i = D.materials["Roof"].node_tree.nodes["Principled BSDF"].inputs
        colours = [was["Roof"][0], (0.55, 0.10, 0.60, 1), (0.04, 0.20, 0.75, 1), (0.02, 0.45, 0.40, 1), (0.90, 0.38, 0.02, 1)]
        k = min(max((t - 7.2) / 0.55, 0), 3.999)
        a, b = colours[int(k)], colours[int(k) + 1]
        k = ease(k - int(k), 0.2, 0.9)
        i["Base Color"].default_value = [x + (y - x) * k for x, y in zip(a, b)]
        words = ("Paint it", "Material: Roof")
    if t > 9.6:
        select("Ground")
        k = ease(t, 10.0, 12.6)
        a = was["ground"].copy()
        a[:, 2] += hill(a[:, 0], a[:, 1], k)
        me = o["Ground"].data
        me.vertices.foreach_set("co", a.ravel())
        me.update()
        for x, p, _ in was["pines"]:
            x.location = (p[0], p[1], p[2] + float(hill(p[0], p[1], k)))
        o["Ground"].show_wire = 9.8 < t < 13.2
        words = ("Reshape it", "Mesh: Ground, %s triangles" % format(18432, ","))
    if t > 13.4:
        select("Toy Head")
        k = hop(ease(t, 13.6, 15.0))
        h = o["Toy Head"]
        h.location = PLACE + Vector((0, 0, 3.1 + 0.15 * math.sin(t * 2)))
        h.scale = (max(k, 0.001) * 1.5,) * 3
        h.rotation_euler = (0, 0, t * 1.4)
        for i, c in enumerate(was["copies"]):
            k = hop(max(0.0, min(1.0, (t - 15.0 - i * 0.09) / 0.8)))
            a = i / 12 * math.tau + t * 0.5
            c.location = PLACE + Vector((3.5 * math.cos(a), 3.5 * math.sin(a), 1.8 + 0.35 * math.sin(a * 2 + t * 2)))
            c.scale = (max(k, 0.001) * 0.5,) * 3
            c.rotation_euler = (0, 0, a + math.pi / 2)
        words = ("Add to it", "13 new objects, one mesh")
    if t > 17:
        select("Sun")
        dusk, dark = ease(t, 17.2, 19.0), ease(t, 19.0, 21.2)
        sun = o["Sun"]
        e = was["Sun"][1]
        sun.rotation_euler = (e[0] + 0.55 * dusk, e[1], e[2] + 1.2 * dusk)
        sun.data.energy = was["sun"][0] * (1 - 0.25 * dusk) * (1 - 0.80 * dark)
        sun.data.color = [x + (y - x) * dusk for x, y in zip(was["sun"][1], (1.0, 0.45, 0.20))]
        back = C.scene.world.node_tree.nodes["Background"].inputs
        c = np.array(was["sky"][0])
        c = c + (np.array((0.55, 0.25, 0.22, 1)) - c) * dusk
        back[0].default_value = c + (np.array((0.035, 0.07, 0.20, 1)) - c) * dark
        back[1].default_value = was["sky"][1] * (1 - 0.15 * dark)
        D.materials["Window"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = was["Window"][1] * (1 + 3 * dark)
        words = ("Light it", "Light: Sun")
    if t > 22.2:
        select()
        words = ("Then save it", "The finished game runs without Blender")
    return words


def window_picture(path):
    w, area = view_area()
    with C.temp_override(window=w, area=area, region=next(r for r in area.regions if r.type == "WINDOW")):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=8)          # more than one: Blender's picture gets clearer each time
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
    scene(0)
    for _ in range(12):             # the materials are made ready
        window_picture(os.path.join(FILM, "blender.png"))
        yield 0.5
    helper = subprocess.Popen([os.environ.get("GMBLENDER_PYTHON", "python"), os.path.join(HERE, "film_join.py"), FILM], stdin=subprocess.PIPE)
    shot = os.path.join(FILM, "blender.png")
    began = time.monotonic()
    for n in range(0, FPS * SECONDS, EVERY):
        words = scene(n / FPS)
        C.view_layer.update()
        window_picture(shot)
        w, area = view_area()
        r = next(r for r in area.regions if r.type == "WINDOW")
        gw = 1280
        gh = round(gw * r.height / r.width)
        ask(["film", gw, gh, "gmblender_film.raw"])
        with open(GAME, "rb") as f:
            got = f.read()
        if len(got) != gw * gh * 4:
            raise RuntimeError("the game's picture has %d bytes" % len(got))
        text = "\n".join((*words, shot)).encode()
        place = (r.x, r.y, r.width, r.height, w.width, w.height)
        helper.stdin.write(struct.pack("<10i", n, len(text), gw, gh, *place) + text + got)
        helper.stdin.flush()
        while os.path.exists(shot):     # the helper has read it
            time.sleep(0.002)
            if helper.poll() is not None:
                raise RuntimeError("film_join.py has ended")
        if n % 60 == 0:
            print("picture", n, "%.0f s" % (time.monotonic() - began), flush=True)
        yield 0.001
    helper.stdin.close()
    helper.wait()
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


if __name__ == "__main__":
    C.preferences.view.show_splash = False
    main()
