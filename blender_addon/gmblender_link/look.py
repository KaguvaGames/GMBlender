# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Blender's colour management (AgX, Filmic, Standard..., the look, exposure and gamma) as a small table of colours, so that
the game's picture matches Blender's. The table comes from the colour library and the configuration Blender itself uses.

SIZE x SIZE x SIZE colours: red runs fastest, then green, then blue. The picture is SIZE * SIZE wide and SIZE high: one
SIZE x SIZE square per step of blue. Step i of a channel stands for the light (2 ** (14 * i / (SIZE - 1)) - 1) / 256, which
goes from 0 to 64."""
import os

import bpy
import numpy as np

SIZE = 32

_config = None


def signature(scene):
    v, d = scene.view_settings, scene.display_settings
    return (d.display_device, v.view_transform, v.look, round(v.exposure, 4), round(v.gamma, 4))


def _processor(sign):
    global _config
    import PyOpenColorIO as ocio
    display, view, look, _, _ = sign
    if _config is None:
        _config = ocio.Config.CreateFromFile(os.path.join(bpy.utils.system_resource("DATAFILES"), "colormanagement", "config.ocio"))
    group, source = ocio.GroupTransform(), ocio.ROLE_SCENE_LINEAR
    if look and look != "None":
        found = _config.getLook(look)
        out = found.getProcessSpace() if found is not None else ""
        if out:
            group.appendTransform(ocio.LookTransform(src=source, dst=out, looks=look))
            source = out
    group.appendTransform(ocio.DisplayViewTransform(src=source, display=display, view=view, looksBypass=source != ocio.ROLE_SCENE_LINEAR))
    return _config.getProcessor(group).getDefaultCPUProcessor()


def table(sign):
    """(SIZE * SIZE * SIZE, 4) u8, or None when this Blender has no Python module for its colours."""
    try:
        cpu = _processor(sign)
    except Exception as e:       # a Blender built without it, or a configuration of the user's own
        print("GMBlender Link: no colour table (%s)" % e)
        return None
    step = (np.exp2(14.0 * np.arange(SIZE) / (SIZE - 1)) - 1.0) / 256.0
    rgb = np.empty((SIZE, SIZE, SIZE, 3), np.float32)
    rgb[..., 0] = step[None, None, :]
    rgb[..., 1] = step[None, :, None]
    rgb[..., 2] = step[:, None, None]
    rgb = np.ascontiguousarray(rgb.reshape(-1, 3) * np.float32(2.0 ** sign[3]))
    cpu.applyRGB(rgb)
    rgb = np.clip(np.nan_to_num(rgb), 0.0, 1.0)
    if sign[4] != 1.0:
        rgb = rgb ** (1.0 / max(sign[4], 1e-3))
    out = np.full((SIZE ** 3, 4), 255, np.uint8)
    out[:, :3] = np.round(rgb * 255.0)
    return out


def picture(colours):
    """The table as the rows of a picture."""
    return np.ascontiguousarray(colours.reshape(SIZE, SIZE, SIZE, 4).transpose(1, 0, 2, 3))
