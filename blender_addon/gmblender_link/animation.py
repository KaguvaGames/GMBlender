# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Rigs, poses and animation clips. A clip is sampled: one set of matrices (or shape key values) per frame, so the game
plays it by looking up numbers. Curves are read without moving Blender's timeline; what constraints and drivers add to a
pose is only in the live pose and in clips made with the "Bake clips" button (bake)."""
import zlib

import numpy as np
from mathutils import Matrix
from bpy_extras import anim_utils

from . import axes

MAX_FRAMES = 3000
ROTATIONS = {"rotation_quaternion": 4, "rotation_euler": 3, "rotation_axis_angle": 4}


def rest_matrices(bones):
    """(n, 4, 4) float64 rest matrices in the armature's space."""
    return np.array([b.matrix_local for b in bones], np.float64).reshape(-1, 4, 4)


def rig(arm):
    """The "rig" item of an armature object."""
    bones = arm.data.bones
    number = {b.name: i for i, b in enumerate(bones)}
    rest = axes.matrices(rest_matrices(bones)) if len(bones) else np.zeros((0, 12), np.float32)
    return {"bones": [[b.name, number[b.parent.name] if b.parent else -1, round(b.length, 6)] for b in bones],
            "rest": [round(float(x), 6) for x in rest.reshape(-1)]}


def pose(evaluated, inverse_rest):
    """How far every bone is from its rest place: (n, 12) float32 in GameMaker's axes, row by row."""
    bones = evaluated.pose.bones
    n = len(bones)
    flat = np.empty(n * 16, np.float32)
    bones.foreach_get("matrix", flat)
    # foreach_get gives each matrix column by column
    m = flat.reshape(n, 4, 4).transpose(0, 2, 1).astype(np.float64)
    return axes.rows(axes.matrices(m @ inverse_rest))


def _quaternions(q):
    q = q / np.maximum(np.sqrt((q * q).sum(axis=1)), 1e-12)[:, None]
    w, x, y, z = q.T
    m = np.zeros((len(q), 4, 4))
    m[:, 0, 0], m[:, 0, 1], m[:, 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)
    m[:, 1, 0], m[:, 1, 1], m[:, 1, 2] = 2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)
    m[:, 2, 0], m[:, 2, 1], m[:, 2, 2] = 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)
    m[:, 3, 3] = 1
    return m


def _rotation(values, mode):
    if mode == "QUATERNION":
        return _quaternions(values)
    if mode == "AXIS_ANGLE":
        axis = values[:, 1:] / np.maximum(np.sqrt((values[:, 1:] ** 2).sum(axis=1)), 1e-12)[:, None]
        half = values[:, :1] / 2
        return _quaternions(np.concatenate([np.cos(half), axis * np.sin(half)], axis=1))
    turns = {}
    for i, letter in enumerate("XYZ"):
        c, s = np.cos(values[:, i]), np.sin(values[:, i])
        m = np.zeros((len(values), 4, 4))
        m[:] = np.eye(4)
        a, b = {"X": (1, 2), "Y": (2, 0), "Z": (0, 1)}[letter]
        m[:, a, a], m[:, a, b], m[:, b, a], m[:, b, b] = c, -s, s, c
        turns[letter] = m
    # the first letter of the mode turns first
    return turns[mode[2]] @ turns[mode[1]] @ turns[mode[0]]


def _sample(curves, frames, defaults):
    """(frames, n) values of one property; curves: {array index: FCurve}."""
    out = np.empty((len(frames), len(defaults)))
    for i, d in enumerate(defaults):
        c = curves.get(i)
        out[:, i] = d if c is None else [c.evaluate(f) for f in frames]
    return out


def basis(curves, frames, mode, defaults=None):
    """(frames, 4, 4) matrices of an object's or a bone's own transform. curves: {property: {index: FCurve}}."""
    d = defaults or {}
    loc = _sample(curves.get("location", {}), frames, d.get("location", (0, 0, 0)))
    scale = _sample(curves.get("scale", {}), frames, d.get("scale", (1, 1, 1)))
    name = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(mode, "rotation_euler")
    rest = {"rotation_quaternion": (1, 0, 0, 0), "rotation_axis_angle": (0, 0, 1, 0), "rotation_euler": (0, 0, 0)}[name]
    m = _rotation(_sample(curves.get(name, {}), frames, d.get(name, rest)), mode)
    m[:, :3, :3] *= scale[:, None, :]
    m[:, :3, 3] = loc
    return m


def channels(action, slot):
    """The curves of one slot of an action."""
    bag = anim_utils.action_get_channelbag_for_slot(action, slot)
    return list(bag.fcurves) if bag is not None else []


def signature(curves):
    """Changes when a key does. Blender also reports an action as changed when it was only given to an object."""
    total = 0
    for c in curves:
        points = np.empty(len(c.keyframe_points) * 2, np.float32)
        for name in ("co", "handle_left", "handle_right"):
            c.keyframe_points.foreach_get(name, points)
            total = zlib.crc32(points.tobytes(), total)
        total = zlib.crc32(c.data_path.encode(), total)
    return total


def slot_for(action, owner_id, id_type):
    """The slot an action would use for this data-block, or None."""
    ad = owner_id.animation_data
    if ad is not None and ad.action == action and ad.action_slot is not None:
        return ad.action_slot
    for s in action.slots:
        if s.target_id_type in (id_type, "UNSPECIFIED"):
            return s
    return None


def frame_list(action):
    a, b = action.curve_frame_range
    if action.use_frame_range:
        a, b = action.frame_start, action.frame_end
    first = int(np.floor(a))
    return list(range(first, min(int(np.ceil(b)), first + MAX_FRAMES) + 1))


def bone_curves(curves):
    """{bone name: {property: {index: FCurve}}}"""
    out = {}
    for c in curves:
        path = c.data_path
        if path.startswith('pose.bones["'):
            end = path.rfind('"].')
            name = path[12:end].replace('\\"', '"').replace("\\\\", "\\")
            out.setdefault(name, {}).setdefault(path[end + 3:], {})[c.array_index] = c
    return out


def object_curves(curves):
    out = {}
    for c in curves:
        if c.data_path in ("location", "scale") or c.data_path in ROTATIONS:
            out.setdefault(c.data_path, {})[c.array_index] = c
    return out


def pose_clip(arm, curves, frames):
    """Generator: yields None between bones, then (frames, n, 12) float32."""
    bones = arm.data.bones
    poses = arm.pose.bones
    n = len(bones)
    by_bone = bone_curves(curves)
    rest = rest_matrices(bones)
    inverse = np.linalg.inv(rest)
    number = {b.name: i for i, b in enumerate(bones)}
    world = [None] * n
    out = np.empty((len(frames), n, 12), np.float32)
    eye = np.broadcast_to(np.eye(4), (len(frames), 4, 4))
    for i, b in enumerate(bones):           # parents always come before their children
        own = by_bone.get(b.name)
        m = basis(own, frames, poses[b.name].rotation_mode) if own else eye
        if b.parent is None:
            world[i] = rest[i] @ m
        else:
            p = number[b.parent.name]
            if b.use_inherit_rotation and b.inherit_scale == "FULL" and b.use_local_location:
                world[i] = world[p] @ (inverse[p] @ rest[i]) @ m
            else:
                world[i] = np.array([b.convert_local_to_pose(
                    Matrix(m[f]), b.matrix_local, parent_matrix=Matrix(world[p][f]),
                    parent_matrix_local=b.parent.matrix_local) for f in range(len(frames))])
        out[:, i] = axes.rows(axes.matrices(world[i] @ inverse[i]))
        yield None
    yield out


def object_clip(ob, curves, frames, before):
    """(frames, 12) float32: the object's matrix in its parent's space. before: the parent's constant part (4 x 4)."""
    own = object_curves(curves)
    name = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(ob.rotation_mode, "rotation_euler")
    defaults = {"location": tuple(ob.location), "scale": tuple(ob.scale), name: tuple(getattr(ob, name))}
    return axes.matrices(np.array(before, np.float64).reshape(4, 4) @ basis(own, frames, ob.rotation_mode, defaults))


def shape_clip(key, curves, frames):
    """(frames, keys without the first) float32"""
    blocks = list(key.key_blocks)[1:]
    number = {'key_blocks["%s"].value' % b.name.replace("\\", "\\\\").replace('"', '\\"'): i for i, b in enumerate(blocks)}
    out = np.empty((len(frames), len(blocks)), np.float32)
    out[:] = [0.0 if b.mute else b.value for b in blocks]
    for c in curves:
        i = number.get(c.data_path)
        if i is not None:
            out[:, i] = [c.evaluate(f) for f in frames]
    return out
