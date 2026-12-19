# SPDX-License-Identifier: GPL-3.0-or-later
"""What tests/scenario.py is made of: questions to the game, small scenes, pictures of both sides."""
import base64
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "blender_addon"), os.path.join(HERE, "..", "tools")]
import gmblender_link as addon  # noqa: E402
from gmblender_link import axes, session  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PORT = int(ARGS[0]) if ARGS else 47800
EVERYWHERE = len(ARGS) > 1 and ARGS[1] == "1"
CODE = ARGS[2] if len(ARGS) > 2 else "246810"
OUT = os.environ.get("GMBLENDER_OUT", os.path.join(HERE, "..", "output", "pictures"))
D, C = bpy.data, bpy.context
passed = failed = 0
answers = {}
number = 0
last = {}


def check(name, ok, extra=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, str(extra)[:600], flush=True)


def near(a, b, limit=2e-3):
    return np.shape(a) == np.shape(b) and bool(np.all(np.abs(np.array(a, float) - np.array(b, float)) < limit))


def heard(name, value):
    if name == "answer":
        answers[value["id"]] = value


def wait(test, seconds=40.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        addon.current.pump(0.05)
        if test():
            return True
        time.sleep(0.004)
    return False


def state(what):
    """For a run that stands still: what the link is waiting for."""
    s = addon.current
    print(what, "idle", s.idle(), "revision", s.link.revision, "log", list(s.link.log)[-6:])
    print("   left to do:", {k: len(v) if hasattr(v, "__len__") else v for k, v in vars(s).items()
                             if k in ("list_changed", "moved", "moving", "posed", "dirty_objects", "routine", "dirty_meshes", "dirty_materials", "dirty_images",
                                      "dirty_clips", "clip_job", "clips_changed", "dirty_data", "fresh", "again", "last_poll", "poll_cost") and v}, "packing", list(s.worker.busy)[:5])
    for g in s.link.games:
        print("  ", g.name, "ready", g.ready, "synced", g.synced, "sent", g.sent, "confirmed", g.confirmed, "live", g.live_mark, "pieces", g.pieces,
              "channels", len(g.channels), flush=True)


def ask(*questions, what="questions", **more):
    """Puts the questions into the scene and waits for the answers."""
    global number, last
    C.view_layer.update()
    if not addon.current.settle(C, 60):       # what was changed goes first
        state("not settled")
    number += 1
    C.scene["ask"] = json.dumps(dict(more, id=number, what=what, q=questions))
    C.view_layer.update()
    addon.current.settle(C, 40)
    if not wait(lambda: number in answers, 90):
        state("no answer")
        raise RuntimeError("the game doesn't answer question %d" % number)
    last = answers.pop(number)
    return last["a"]


def one(*question):
    return ask(list(question))[0]


def world(o):
    """The matrix a GameMaker game should have for this object."""
    m = axes.matrix(o.matrix_world)
    return [*m[0:3], 0, *m[3:6], 0, *m[6:9], 0, *m[9:12], 1]


def material(name, colour=(0.8, 0.8, 0.8), **inputs):
    m = D.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Base Color"].default_value = (*colour, 1)
    for k, v in inputs.items():
        b[k.replace("_", " ")].default_value = v
    return m


def put(name, data, place=(0, 0, 0), turn=(0, 0, 0), size=(1, 1, 1)):
    o = D.objects.new(name, data)
    C.scene.collection.objects.link(o)
    o.location, o.rotation_euler, o.scale = place, turn, size
    return o


def from_op(op, name, mat=None, smooth=False, **k):
    op(**k)
    o = C.view_layer.objects.active
    o.name = o.data.name = name
    if mat is not None:
        o.data.materials.append(mat)
    if smooth:
        o.data.shade_smooth()
    return o


# -- pictures ----------------------------------------------------------------------------------------------------------
W, H = 320, 180


def render(samples=24):
    """What Blender makes of the scene: direct light only and no shadows, as the game draws it."""
    s = C.scene
    s.render.engine = "CYCLES"
    s.cycles.device, s.cycles.samples, s.cycles.use_denoising = "CPU", samples, False
    s.cycles.max_bounces = s.cycles.diffuse_bounces = s.cycles.glossy_bounces = 0
    s.cycles.transparent_max_bounces, s.cycles.sample_clamp_indirect, s.cycles.sample_clamp_direct = 8, 0, 0
    s.cycles.filter_width, s.cycles.pixel_filter_type = 1.0, "BOX"
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = W, H, 100
    s.render.film_transparent, s.render.image_settings.file_format = False, "PNG"
    for light in D.lights:
        light.use_shadow = False
    path = os.path.join(bpy.app.tempdir, "r.png")
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = D.images.load(path)
    a = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(a)
    D.images.remove(img)
    return np.clip(a.reshape(H, W, 4)[::-1, :, :3], 0, 1)


def game_picture(text):
    return np.frombuffer(base64.b64decode(text), np.uint8).reshape(H, W, 4)[..., :3].astype(np.float32) / 255


def save(name, *pictures):
    os.makedirs(OUT, exist_ok=True)
    a = np.concatenate(pictures, axis=1)
    img = D.images.new("out", a.shape[1], a.shape[0])
    full = np.ones((*a.shape[:2], 4), np.float32)
    full[..., :3] = a[::-1]
    img.pixels.foreach_set(full.ravel())
    img.filepath_raw, img.file_format = os.path.join(OUT, name + ".png"), "PNG"
    img.save()
    D.images.remove(img)


def compare(name, text, mean=0.02, shape=0.012, truth=None):
    """The game's picture against Blender's: the average difference, and the share of pixels that are clearly different."""
    if not isinstance(text, str):
        check(name, False, text)
        return None
    mine, theirs = game_picture(text), render() if truth is None else truth
    off = np.abs(mine - theirs).max(axis=2)
    # an edge may lie half a pixel away: a pixel counts when no neighbour of Blender's fits either
    best = np.full((H, W), 9.0)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            best = np.minimum(best, np.abs(mine - np.roll(theirs, (dy, dx), (0, 1))).max(axis=2))
    wrong = float((best > 0.12).mean())
    save(name, theirs, mine, np.clip(off[..., None].repeat(3, axis=2) * 4, 0, 1))
    print("picture %-22s average difference %.4f, clearly different %.4f" % (name, off.mean(), wrong), flush=True)
    check("picture " + name, off.mean() < mean and wrong < shape, (float(off.mean()), wrong))
    return theirs


# -- the steps -----------------------------------------------------------------------------------------------------------
def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = addon.current
    s.reset()
    w = D.worlds.new("World")
    C.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.3, 0.5, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.5


def camera(place, at, lens=35, **more):
    c = D.cameras.new("Cam")
    c.lens = lens
    for k, v in more.items():
        setattr(c, k, v)
    o = put("Cam", c, place)
    o.rotation_euler = (Vector(at) - Vector(place)).to_track_quat("-Z", "Y").to_euler()
    C.scene.camera = o
    C.scene.render.resolution_x, C.scene.render.resolution_y = W, H
    C.view_layer.update()
    return o


def lamp(kind, name, energy, place, at=(0, 0, 0), colour=(1, 1, 1), **more):
    l = D.lights.new(name, kind)
    l.energy, l.color = energy, colour
    for k, v in more.items():
        setattr(l, k, v)
    o = put(name, l, place)
    o.rotation_euler = (Vector(at) - Vector(place)).to_track_quat("-Z", "Y").to_euler()
    return o
