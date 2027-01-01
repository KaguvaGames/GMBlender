# SPDX-License-Identifier: GPL-3.0-or-later
"""How long a change takes from Blender to the game: a Blender with a window, its add-on working on its own timer as for a person.

    blender --factory-startup --python tests/delay.py -- 47800

Start the demo with GMBLENDER_TEST=1 beside it. Every time is from the change to the moment the game's answer with the new value is back in Blender, so
the change alone takes less. It is not the time until the screen shows it."""
import json
import os
import sys
import time
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bench import C, D, PORT, addon, answers, heard, session  # noqa: E402

TIMES = 40
came = {}


def answer(name, value):
    heard(name, value)
    if name == "answer":
        came[value["id"]] = time.perf_counter()


def principled(material):
    return next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs


def steps():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "..", "samples", "harbour.blend"))
    yield 1.0
    s = addon.start(PORT, False, "246810", None, lambda _t: None)
    if s is None:
        raise RuntimeError(addon.problem)
    session.listeners.append(answer)
    while not any(g.ready for g in s.link.games):
        yield 0.2
    yield 8.0
    house, lamp, hill = D.objects["Boat House"], D.objects["Lamp Pier"], D.objects["Island"]
    paint = next(m for m in D.materials if m.users and m.node_tree and any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes) and not principled(m)["Roughness"].is_linked)
    z, power, top, number = house.location.z, lamp.data.energy, max(hill.data.vertices, key=lambda v: v.co.z).index, 0

    def move(k):
        house.location.z = z + 0.01 * k

    def light(k):
        lamp.data.energy = power * (1 + 0.01 * k)

    def material(k):
        principled(paint)["Roughness"].default_value = 0.3 + 0.01 * k

    def shape(k):
        hill.data.vertices[top].co.z += 0.05
        hill.data.update()
    count = sum(len(p.vertices) - 2 for p in hill.data.polygons)
    for name, change, q in (("an object moved", move, ["object", "Boat House"]), ("a light's strength", light, ["light", "Lamp Pier"]),
                            ("a material", material, ["material", paint.name]), ("a mesh of %d triangles" % count, shape, ["object", "Island"])):
        took, old, again = [], None, 0
        for k in range(TIMES + 1):
            began = time.perf_counter()
            change(k)
            while True:
                number += 1
                C.scene["ask"] = json.dumps({"id": number, "what": "questions", "q": [q]})
                while number not in came:
                    if time.perf_counter() - began > 20:
                        raise RuntimeError("no new value: " + name)
                    yield 0.001
                a = answers.pop(number)["a"]
                if a != old:
                    break
                again += 1      # the answer was quicker than the change: asked again
            if k > 0:           # the first one only tells the old value
                took.append(1000 * (came[number] - began))
            old = a
            yield 0.15 + 0.013 * (k % 7)
        took.sort()
        print("DELAY %s: half of them within %.0f ms, 95 of 100 within %.0f ms, longest %.0f ms (%d times, asked again %d times)" % (
            name, took[len(took) // 2], took[int(len(took) * 0.95)], took[-1], len(took), again), flush=True)
    C.scene["ask"] = json.dumps({"id": number + 1, "what": "end", "q": []})
    yield 2.0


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
