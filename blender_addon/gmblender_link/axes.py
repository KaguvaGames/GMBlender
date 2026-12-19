# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Blender's axes to GameMaker's: the only place where they are converted.

Blender is right-handed with Z up. GameMaker's 3D (matrix_build_lookat with 0, 0, 1 as "up") is left-handed. Mirroring Y
turns one into the other and keeps Z up: (x, y, z) -> (x, -y, z). GMglTF's GltfAxes.ZUpLeftHanded gives the same axes, so a
scene saved to a .glb file and the live scene match.

A mirror also turns triangles inside out, so their corner order is swapped (pack.py does it with FLIP), and a matrix M
becomes S M S with S = diag(1, -1, 1): the arrow a matrix calls "its y axis" points the other way. A camera or a light
looks along its own -Z in both worlds.

Matrices are sent as 12 numbers: the x, y and z axes and the position. GameMaker's array is those four, each followed by
0, 0, 0 and 1.
"""
import numpy as np

MIRROR = np.array((1.0, -1.0, 1.0), np.float32)
FLIP = (0, 2, 1)         # order of a triangle's corners


def points(a):
    """Positions, normals or offsets: an (n, 3) float32 array, changed in place."""
    a[:, 1] *= -1.0
    return a


def matrix(m):
    """A mathutils.Matrix as 12 floats."""
    a, b, c = m[0], m[1], m[2]
    return (a[0], -b[0], c[0], -a[1], b[1], -c[1], a[2], -b[2], c[2], a[3], -b[3], c[3])


def matrices(a):
    """An (n, 4, 4) or (n, 3, 4) array of Blender matrices (rows first) as (n, 12) float32."""
    s = MIRROR
    out = np.empty((len(a), 12), np.float32)
    out[:, 0:3] = a[:, :3, 0] * s
    out[:, 3:6] = a[:, :3, 1] * -s
    out[:, 6:9] = a[:, :3, 2] * s
    out[:, 9:12] = a[:, :3, 3] * s
    return out


def rows(a):
    """The same (n, 12) matrices row by row (x x, y x, z x, position x, then y, then z): what the skinning shader and
    GMglTF's GltfMatrixLayout.Mat3x4 use."""
    return a[:, (0, 3, 6, 9, 1, 4, 7, 10, 2, 5, 8, 11)]


def uv(a):
    """Blender's v = 0 is the bottom of the picture, GameMaker's is the top."""
    a[:, 1] = 1.0 - a[:, 1]
    return a
