# SPDX-License-Identifier: GPL-3.0-or-later
"""The add-on as a user has it: installed from its zip in a Blender with a window, driven with simulated keys.

    blender --factory-startup --enable-event-simulate --python tests/window_test.py -- <gmblender_link zip> <output folder>

Set BLENDER_USER_RESOURCES to an empty folder first: the add-on is installed there, and nothing of your own Blender is touched.
The link is moved only by the add-on's own timer. The game's side is tests/client.py on a thread; a real game may be
connected at the same time (start it with GMBLENDER_TEST=1), and is then asked for a picture of Blender's view."""
import base64
import json
import os
import sys
import threading
import time
import traceback

import bpy
import numpy as np
from mathutils import Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from client import Client  # noqa: E402

ZIP, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
D, C = bpy.data, bpy.context
passed = failed = 0
game = None
alive = True


def check(name, ok, extra=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print("ok  " if ok else "FAIL", name, "" if ok else str(extra)[:400], flush=True)


def listen():
    try:
        while alive:
            game.next()
    except Exception as e:
        game.ended = e


def area():
    w = C.window_manager.windows[0]
    return w, next(a for a in w.screen.areas if a.type == "VIEW_3D")


def region(kind="WINDOW"):
    return next(r for r in area()[1].regions if r.type == kind)


def key(k, value="PRESS", **more):
    w, _ = area()
    r = region()
    x, y = r.x + r.width // 2, r.y + r.height // 2
    w.event_simulate(type=k, value=value, x=x, y=y, **more)


def tap(k, **more):
    key(k, **more)
    more.pop("unicode", None)
    key(k, "RELEASE", **more)


def in_view(op, *a, **k):
    w, ar = area()
    with C.temp_override(window=w, area=ar, region=region()):
        return op(*a, **k)


def shot(name):
    in_view(bpy.ops.screen.screenshot, filepath=os.path.join(OUT, name + ".png"))


def uid(name):
    return next((int(k[7:]) for k, v in list(game.items.items()) if k.startswith("object:") and v.get("name") == name), 0)


def place(name):
    return game.moves.get(uid(name), (0,) * 12)[9:]


def shape(name="Cube"):
    """What the game has of a cube around its own middle: triangles, and whether every normal points outwards along an axis."""
    m = game.items["mesh:" + game.items["object:%d" % uid(name)]["mesh"]]
    v = np.frombuffer(bytes(game.blobs[m["blobs"][m["parts"][0]["b"]]]), pack.STATIC)
    out = np.einsum("ij,ij->i", v["p"], v["n"])
    return m["tris"], len(v), bool(np.allclose(out, 1.0, atol=1e-3)), np.round(np.unique(v["n"], axis=0), 2).tolist()[:8]


def places():
    """The objects the game has in another place than Blender."""
    off = []
    for o in C.view_layer.objects:
        want = axes.matrix(o.matrix_world if o.parent is None else o.parent.matrix_world.inverted_safe() @ o.matrix_world)
        if not np.allclose(game.moves.get(uid(o.name), (0,) * 12), want, atol=1e-4):
            off.append(o.name)
    return off


def until(test, seconds=10.0):
    """For the steps: waits without stopping Blender. The result is in until.ok"""
    end = time.monotonic() + seconds
    until.ok = False
    while time.monotonic() < end:
        try:
            if test():
                until.ok = True
                return
        except (KeyError, StopIteration, RuntimeError, IndexError):
            pass                  # the other thread is in the middle of something
        yield 0.05


def steps():
    global game
    yield 1.0
    # -- installing
    r = bpy.ops.extensions.package_install_files(filepath=ZIP, repo="user_default", enable_on_install=True)
    check("installs from its zip", r == {"FINISHED"}, r)
    name = next((a.module for a in C.preferences.addons if a.module.endswith("gmblender_link")), "")
    check("is switched on", name != "", [a.module for a in C.preferences.addons])
    global pack, axes
    addon, pack, axes = (sys.modules[name + m] for m in ("", ".pack", ".axes"))
    check("its preferences are there", C.preferences.addons[name].preferences.port == 47800)
    _, ar = area()
    ar.spaces.active.show_region_ui = True
    yield 0.5
    region("UI").active_panel_category = "GameMaker"
    yield 0.5
    shot("panel_off")
    check("the link is off at first", addon.current is None)
    # -- the link, moved by the timer only
    check("starts", bpy.ops.gmblender.toggle() == {"FINISHED"} and addon.current is not None, addon.problem)
    yield 0.5
    shot("panel_waiting")
    game = Client(47800)
    game.hello(game="Window test", blocks=1, deflate=True, channels=0)
    threading.Thread(target=listen, daemon=True).start()
    yield from until(lambda: game.synced >= 0 and uid("Cube") and uid("Cube") in game.moves)
    check("the timer sends the scene by itself", until.ok, (game.synced, list(game.items)[:20]))
    began = time.monotonic()
    yield from until(lambda: shape()[0] > 0)
    print("the cube's mesh came %.2f s after the cube" % (time.monotonic() - began))
    shot("panel_live")
    check("the cube's normals", until.ok and shape()[2], shape() if until.ok else "no mesh")
    # -- keys, as a user presses them
    cube = D.objects["Cube"]
    for o in C.view_layer.objects:
        o.select_set(o == cube)
    C.view_layer.objects.active = cube
    bpy.ops.ed.undo_push(message="start")
    yield 0.3
    for k in ("G", "X", "TWO", "RET"):
        tap(k, **({"unicode": "2"} if k == "TWO" else {}))
        yield 0.2
    yield from until(lambda: abs(place("Cube")[0] - 2) < 1e-4)
    check("G X 2 moves it in the game", until.ok, (place("Cube"), tuple(cube.location)))
    tap("Z", ctrl=True)
    yield from until(lambda: abs(place("Cube")[0]) < 1e-4)
    check("Ctrl Z moves it back", until.ok, (place("Cube"), tuple(D.objects["Cube"].location)))
    yield from until(lambda: not places())
    check("and leaves everything else where it was", until.ok, places())
    tap("Z", ctrl=True, shift=True)
    yield from until(lambda: abs(place("Cube")[0] - 2) < 1e-4)
    check("Ctrl Shift Z moves it again", until.ok, place("Cube"))
    # halfway through a drag, the game sees it too
    began = len(game.moves)
    tap("G")
    tap("Y")
    for k, u in (("THREE", "3"),):
        tap(k, unicode=u)
    yield from until(lambda: abs(place("Cube")[1] + 3) < 1e-4)
    check("a move is seen before it is confirmed", until.ok, (place("Cube"), began))
    tap("ESC")
    yield from until(lambda: abs(place("Cube")[1]) < 1e-4)
    check("and a cancelled one goes back", until.ok, place("Cube"))
    # -- editing a mesh
    in_view(bpy.ops.object.mode_set, mode="EDIT")
    yield 0.3
    in_view(bpy.ops.mesh.select_all, action="SELECT")
    in_view(bpy.ops.mesh.subdivide, number_cuts=1)
    in_view(bpy.ops.ed.undo_push, message="subdivide")
    yield from until(lambda: shape()[0] == 48 and shape()[2])
    check("edit mode is seen while editing", until.ok, shape())
    tap("Z", ctrl=True)
    yield from until(lambda: shape()[0] == 12 and shape()[2])
    check("and undone", until.ok, shape())
    in_view(bpy.ops.object.mode_set, mode="OBJECT")
    yield 0.5
    check("and right again in object mode", shape()[0] == 12 and shape()[2], shape())
    # -- the view
    views = lambda: sum(1 for b in list(game.other) if b[0] == 6)  # noqa: E731
    before = views()
    check("the 3D view's place came", before > 0)
    r3d = area()[1].spaces.active.region_3d
    r3d.view_rotation = Quaternion((1, 0, 0), 1.1)
    yield from until(lambda: views() > before)
    check("turning the view is seen", until.ok, (before, views()))
    yield 0.5
    before = views()
    yield 1.0
    check("a view at rest sends nothing", views() == before, (before, views()))
    # -- from the game
    game.send({"t": "select", "ids": [uid("Light")], "add": False})
    yield from until(lambda: C.view_layer.objects.active.name == "Light" and D.objects["Light"].select_get() and not D.objects["Cube"].select_get())
    check("the game selects", until.ok, C.view_layer.objects.active)
    yield from until(lambda: game.items["scene:selection"]["on"] == [uid("Light")])
    check("and hears it back", until.ok, game.items.get("scene:selection"))
    tap("Z", ctrl=True)
    yield 0.5
    yield from until(lambda: not places())
    check("every object is in its place after it", until.ok, places())
    check("undo after a selection keeps the link", addon.current is not None and not hasattr(game, "ended"), getattr(game, "ended", ""))
    # -- saving
    path = os.path.join(OUT, "saved", "level.glb")
    check("saves", in_view(bpy.ops.gmblender.save, "EXEC_DEFAULT", filepath=path) == {"FINISHED"})
    saved = json.load(open(path[:-4] + ".json", encoding="utf-8"))
    check("both files", os.path.getsize(path) > 1000 and {o["name"] for o in saved["objects"]} == {"Cube", "Light", "Camera"}, saved["objects"])
    check("saves again", bpy.ops.gmblender.save_again() == {"FINISHED"})
    # -- a real game beside it
    others = [g for g in addon.current.link.games if g.ready and g.name != "Window test"]
    if others:
        answers = []
        sys.modules[name + ".session"].listeners.append(lambda n, v: answers.append(v) if n == "answer" else None)
        yield 0.5
        C.scene["ask"] = json.dumps({"id": 1, "what": "questions", "q": [["picture", 480, 270, "view"]]})
        yield from until(lambda: answers, 30)
        check("its normals are still right", shape()[2], shape())
        check("and all the places", not places(), places())
        check("the real game answers", until.ok, [g.name for g in others])
        if answers:
            open(os.path.join(OUT, "game_view.json"), "w").write(json.dumps(answers[0])[:3000000])
        yield 0.5
        shot("panel_two_games")
    else:
        print("no real game is connected")
    # -- another file, and the end
    in_view(bpy.ops.wm.read_homefile, use_factory_startup=False, use_empty=True)
    yield from until(lambda: not any(k.startswith("object:") for k in list(game.items)))
    check("another file replaces the scene", until.ok, list(game.items)[:20])
    check("the link is still on", addon.current is not None and not hasattr(game, "ended"))
    if others:
        C.scene["ask"] = json.dumps({"id": 2, "what": "end", "q": []})
        yield 2.0
    print("warnings:", addon.current.warnings, "longest slice: %.0f ms" % addon.current.stats["worst_ms"])
    check("no warnings", not addon.current.warnings, addon.current.warnings)
    bpy.ops.preferences.addon_disable(module=name)
    yield from until(lambda: hasattr(game, "ended"))
    check("switching it off closes the link", until.ok)


def main():
    global alive
    run = steps()

    def tick():
        global failed, alive
        try:
            return next(run)
        except StopIteration:
            pass
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            failed += 1
        alive = False
        print("window test: %d passed, %d failed" % (passed, failed), flush=True)
        bpy.ops.wm.quit_blender()
        return None
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


os.makedirs(OUT, exist_ok=True)
C.preferences.view.show_splash = False        # it would take the first keys
main()
