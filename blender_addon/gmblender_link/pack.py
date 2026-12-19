# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Turns the raw arrays read from a Blender mesh into GameMaker vertex data. No bpy here: it runs on the packing thread.

Vertex data is a plain triangle list, ready for vertex_create_buffer_from_buffer, in GMglTF's layout:

  static  (52 bytes)  position 3f, normal 3f, colour 4 x u8 (linear), uv 2f, tangent 4f (w = side of the bitangent)
  skinned (72 bytes)  the same, then 4 joint numbers (u8) and 4 weights (f)

Shape keys are separate blobs, 16 bytes per vertex: offset of the position 3f, offset of the normal 4 x u8
(u8 = offset * 63.5 + 128).
"""
import numpy as np

try:
    from . import axes
except ImportError:      # the tests load this file on its own
    import axes

MAX_TRIANGLES = 21000    # in one vertex buffer
MAX_JOINTS = 64          # in one vertex buffer: what a shader's uniforms can hold everywhere

STATIC = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("c", "u1", 4), ("uv", "<f4", 2), ("t", "<f4", 4)])
SKINNED = np.dtype(STATIC.descr + [("j", "u1", 4), ("w", "<f4", 4)])
KEY = np.dtype([("p", "<f4", 3), ("n", "u1", 4)])


class Raw:
    """What extract.py reads on Blender's main thread. n vertices, t triangles."""
    co = None             # (n, 3) float32
    corner_verts = None   # (loops,) int32
    face_start = None     # (faces,) int32: each face's first corner
    face_slot = None      # (faces,) int32 material slots, or None: all in the first
    tri_loops = None      # (t, 3) int32, or None when every face has 3 or 4 corners
    tri_verts = None      # (t, 3) int32 and
    tri_slot = None       # (t,) int32: made here, by triangles()
    normals = None        # (loops, 3) float32
    uv = None             # (loops, 2) float32 or None
    colour = None         # (loops or n, 4) float32 or None
    colour_per_vertex = False
    joints = None         # (n, 4) int32 bone numbers, -1 = none
    weights = None        # (n, 4) float32
    keys = ()             # (name, (n, 3) float32 offsets) pairs
    slots = 1


def _normalize(a):
    length = np.sqrt(np.einsum("ij,ij->i", a, a))
    length[length < 1e-12] = 1.0
    a /= length[:, None]
    return a


def tangents(pos, nor, uv, verts):
    """Tangents of a triangle list (corner arrays, GameMaker axes): averaged where corners share vertex, normal and uv."""
    t = len(pos) // 3
    p = pos.reshape(t, 3, 3)
    q = uv.reshape(t, 3, 2)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    side = np.where(det < 0, -1.0, 1.0).astype(np.float32)
    # not divided by the determinant: bigger triangles weigh more, and a zero one adds nothing
    tan = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * side[:, None]
    tan = np.repeat(tan, 3, axis=0)
    side3 = np.repeat(side, 3)
    key = np.empty(len(pos), [("v", "<i4"), ("s", "i1"), ("n", "<i2", 3), ("u", "<f4", 2)])
    key["v"], key["s"], key["n"], key["u"] = verts, side3, np.round(nor * 1000), uv
    _, first, back = np.unique(key.view("V%d" % key.dtype.itemsize), return_index=True, return_inverse=True)
    back = back.reshape(-1)
    total = np.empty((len(first), 3), np.float32)
    for i in range(3):
        total[:, i] = np.bincount(back, weights=tan[:, i], minlength=len(first))
    tan = total[back]
    tan -= nor * np.einsum("ij,ij->i", tan, nor)[:, None]
    weak = np.einsum("ij,ij->i", tan, tan) < 1e-16
    if weak.any():       # no uvs, or flat ones: any direction along the surface
        n = nor[weak]
        axis = np.where(np.abs(n[:, 2:3]) < 0.9, np.float32([[0, 0, 1]]), np.float32([[1, 0, 0]]))
        tan[weak] = np.cross(axis, n)
    _normalize(tan)
    out = np.empty((len(pos), 4), np.float32)
    out[:, :3] = tan
    # cross(normal, tangent) * w points up in the picture: the green of Blender's and glTF's normal maps
    out[:, 3] = -side3
    return out


def _vertex_normals(co, tris):
    """Smooth normals as Blender makes them (each face weighed by its angle at the vertex), and the faces' own."""
    p = co[tris]
    face = _normalize(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]))
    total = np.zeros((len(co), 3), np.float64)
    for i in range(3):
        u = _normalize(p[:, (i + 1) % 3] - p[:, i])
        v = _normalize(p[:, (i + 2) % 3] - p[:, i])
        angle = np.arccos(np.clip(np.einsum("ij,ij->i", u, v), -1.0, 1.0))
        for k in range(3):
            total[:, k] += np.bincount(tris[:, i], weights=face[:, k] * angle, minlength=len(co))
    return _normalize(total.astype(np.float32)), face


def _split_joints(joints, weights, tris):
    """Groups triangles so that no group uses more than MAX_JOINTS bones. Returns [(triangle numbers, bone list)]."""
    used = np.where(weights > 0, joints, -1)[tris].reshape(len(tris), 12)
    bones = np.unique(used)
    bones = bones[bones >= 0]
    if len(bones) <= MAX_JOINTS:
        return [(np.arange(len(tris)), bones)]
    sets, back = np.unique(np.sort(used, axis=1), axis=0, return_inverse=True)
    back = back.reshape(-1)
    groups = []
    where = np.empty(len(sets), np.int32)
    for i, row in enumerate(sets):
        need = set(int(b) for b in row if b >= 0)
        best = None
        for g, have in enumerate(groups):
            more = len(need - have)
            if len(have) + more <= MAX_JOINTS and (best is None or more < best[0]):
                best = (more, g)
                if more == 0:
                    break
        if best is None:
            groups.append(set())
            best = (0, len(groups) - 1)
        groups[best[1]] |= need
        where[i] = best[1]
    group_of = where[back]
    return [(np.flatnonzero(group_of == g), np.array(sorted(have), np.int32)) for g, have in enumerate(groups)]


def _split_quads(raw, sizes):
    """Faces of 3 and 4 corners as triangles, cut where Blender cuts them: from the first corner to the third, or from the
    second to the fourth when the first cut would fold the face over."""
    start = raw.face_start
    quad = sizes == 4
    first = np.cumsum(sizes - 2) - (sizes - 2)           # each face's first triangle
    out = np.empty((int((sizes - 2).sum()), 3), np.int32)
    out[first] = start[:, None] + np.array((0, 1, 2), np.int32)
    s = start[quad]
    if len(s):
        a, b, c, d = (raw.co[raw.corner_verts[s + k]] for k in range(4))
        diagonal = c - a
        fold = (np.cross(b - a, diagonal) * np.cross(d - a, diagonal)).sum(axis=1) > 0
        out[first[quad] + 1] = s[:, None] + np.array((0, 2, 3), np.int32)
        f, at = s[fold], first[quad][fold]
        out[at] = f[:, None] + np.array((0, 1, 3), np.int32)
        out[at + 1] = f[:, None] + np.array((1, 2, 3), np.int32)
    return out


def triangles(raw):
    """Fills in what the triangles' own tables in Blender would say (they are slow to read)."""
    if raw.tri_verts is None:
        loops = len(raw.corner_verts)
        sizes = np.diff(np.append(raw.face_start, loops))
        if raw.tri_loops is None:
            raw.tri_loops = _split_quads(raw, sizes)
        raw.tri_verts = raw.corner_verts[raw.tri_loops]
        if raw.face_slot is not None:
            raw.tri_slot = np.clip(np.repeat(raw.face_slot, np.maximum(sizes - 2, 0)), 0, raw.slots - 1)
    if raw.tri_slot is None:
        raw.tri_slot = np.zeros(len(raw.tri_verts), np.int32)


def pack(raw):
    """Returns (description, {slot: bytes}) of a mesh: what docs/PROTOCOL.md calls a "mesh" item."""
    parts, blobs = [], {}
    triangles(raw)
    t = len(raw.tri_verts)
    skinned = raw.joints is not None
    lo = raw.co.min(axis=0) if len(raw.co) else np.zeros(3, np.float32)
    hi = raw.co.max(axis=0) if len(raw.co) else np.zeros(3, np.float32)
    names = [k[0] for k in raw.keys]
    if t:
        tv = raw.tri_verts[:, axes.FLIP]
        tl = raw.tri_loops[:, axes.FLIP]
        co = axes.points(raw.co.copy())
        corners = tv.reshape(-1)
        loops = tl.reshape(-1)
        v = np.zeros(t * 3, SKINNED if skinned else STATIC)
        v["p"] = co[corners]
        nor = axes.points(raw.normals[loops])
        v["n"] = nor
        if raw.colour is None:
            v["c"] = 255
        else:
            c = raw.colour[corners if raw.colour_per_vertex else loops]
            v["c"] = np.round(np.clip(c, 0.0, 1.0) * 255.0).astype(np.uint8)
        if raw.uv is not None:
            v["uv"] = axes.uv(raw.uv[loops])
        v["t"] = tangents(v["p"], nor, v["uv"], corners)
        keys = []
        if raw.keys:
            base_vn, base_fn = _vertex_normals(co, tv)
            flat = np.repeat(base_fn, 3, axis=0)
            is_flat = (np.einsum("ij,ij->i", flat, nor) > 0.9999)[:, None]
            for _, offset in raw.keys:
                offset = axes.points(offset.copy())
                vn, fn = _vertex_normals(co + offset, tv)
                dn = np.where(is_flat, np.repeat(fn - base_fn, 3, axis=0), (vn - base_vn)[corners])
                k = np.empty(t * 3, KEY)
                k["p"] = offset[corners]
                k["n"][:, :3] = np.clip(np.round(dn * 63.5) + 128, 0, 255).astype(np.uint8)
                k["n"][:, 3] = 255
                keys.append(k)
        weights = None
        if skinned:
            weights = raw.weights.copy()
            weights[raw.joints < 0] = 0.0
            total = weights.sum(axis=1)
            total[total < 1e-8] = 1.0
            weights /= total[:, None]
        for slot in range(max(1, raw.slots)):
            mine = np.flatnonzero(raw.tri_slot == slot)
            if not len(mine):
                continue
            groups = _split_joints(raw.joints, weights, tv[mine]) if skinned else [(np.arange(len(mine)), None)]
            for chosen, bones in groups:
                tri = mine[chosen]
                if bones is not None and not len(bones):
                    bones = np.zeros(1, np.int32)
                for start in range(0, len(tri), MAX_TRIANGLES):
                    some = tri[start:start + MAX_TRIANGLES]
                    index = (some[:, None] * 3 + np.arange(3)).reshape(-1)
                    data = v[index]
                    number = len(parts)
                    part = {"slot": slot, "n": len(index), "b": "v%d" % number}
                    if skinned:
                        # a corner without a weight follows the part's first bone with weight 0: it stays in place
                        j = np.searchsorted(bones, raw.joints[corners[index]]).clip(0, len(bones) - 1)
                        data["j"] = j
                        data["w"] = weights[corners[index]]
                        part["bones"] = bones.tolist()
                    blobs["v%d" % number] = data.tobytes()
                    for i, k in enumerate(keys):
                        blobs["k%d_%d" % (number, i)] = k[index].tobytes()
                    parts.append(part)
    # the box, in GameMaker's axes
    box = [float(lo[0]), float(-hi[1]), float(lo[2]), float(hi[0]), float(-lo[1]), float(hi[2])]
    return {"skin": 1 if skinned else 0, "keys": names, "parts": parts, "box": box, "tris": t}, blobs


def pixels(values, width, height, srgb_bytes):
    """RGBA u8, top row first, from Blender's float pixels (bottom row first)."""
    a = values.reshape(height, width, 4)
    if not srgb_bytes:   # a float picture holds linear light
        rgb = np.clip(a[..., :3], 0.0, 1.0)
        a = a.copy()
        a[..., :3] = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1 / 2.4) - 0.055)
    return np.round(np.clip(a[::-1], 0.0, 1.0) * 255.0).astype(np.uint8)


def shrink(a, limit):
    """The picture with power-of-two sides of at most limit: they repeat in every browser and on every phone."""
    h, w = a.shape[:2]

    def side(n):
        p = 1
        while p * 2 <= n:
            p *= 2
        if n - p > p * 2 - n:
            p *= 2
        return min(p, limit)
    nw, nh = side(w), side(h)
    if (nw, nh) == (w, h):
        return a
    # weights of the old pixels under each new one, one direction at a time (colour weighed by alpha)
    f = a.astype(np.float32)
    f[..., :3] *= f[..., 3:4] / 255.0
    f = _resample(_resample(f, nh).transpose(1, 0, 2), nw).transpose(1, 0, 2)
    alpha = np.maximum(f[..., 3:4], 1e-3) / 255.0
    f[..., :3] = np.where(f[..., 3:4] > 0.5, f[..., :3] / alpha, 0)
    return np.round(np.clip(f, 0, 255)).astype(np.uint8)


def _resample(f, n):
    old = f.shape[0]
    if old == n:
        return f
    if n > old:
        x = (np.arange(n) + 0.5) * old / n - 0.5
        i = np.floor(x).astype(int)
        k = (x - i)[:, None, None].astype(np.float32)
        return f[i.clip(0, old - 1)] * (1 - k) + f[(i + 1).clip(0, old - 1)] * k
    edges = np.arange(n + 1) * old / n
    total = np.concatenate([np.zeros((1,) + f.shape[1:], np.float64), np.cumsum(f, axis=0, dtype=np.float64)])
    i = np.minimum(edges.astype(int), old - 1)
    k = (edges - i)[:, None, None]
    at = total[i] * (1 - k) + total[i + 1] * k
    return ((at[1:] - at[:-1]) * n / old).astype(np.float32)
