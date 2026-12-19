# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
#
# GMBlender Link, the Blender half of GMBlender. This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version. See the LICENSE file beside this one.
"""Shows the open scene live in a running GameMaker game, and saves it as files for the finished game."""
import json
import os
import secrets
import socket

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import export
from .session import Session

PORT = 47800
current = None               # the running Session
problem = ""
TICK = 1 / 60
_shown = None                # what the panel showed last
_saved = {}                  # scene -> the full path it was saved for the game as, while Blender runs


def new_code():
    return "%06d" % secrets.randbelow(1000000)


def devices_file():
    return os.path.join(bpy.utils.extension_path_user(__package__, create=True), "devices.json")


def load_devices():
    try:
        with open(devices_file(), encoding="utf-8") as f:
            return [d for d in json.load(f) if isinstance(d, str)]
    except (OSError, ValueError):
        return []


def save_device(digest):
    """Called by the link's thread when a device has given the right code."""
    devices = load_devices()[-49:] + [digest]
    with open(devices_file(), "w", encoding="utf-8") as f:
        json.dump(devices, f)


def own_address():
    """This computer's address on the local network (nothing is sent: a UDP socket only picks its route)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "?"
    finally:
        s.close()


def start(port=PORT, everywhere=False, code="", tokens=None, save_token=None, image_limit=2048):
    """Opens the link. Scripts may call it; the panel's button does."""
    global current, problem
    stop()
    try:
        current = Session(port, everywhere, code, tokens, save_token, image_limit)
        problem = ""
    except OSError as e:
        problem = "Port %d is taken by another program: choose another one in the add-on's preferences (%s)" % (port, e.strerror)
        return None
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.1, persistent=True)
    return current


def stop():
    global current
    if current is not None:
        current.stop()
        current = None


def _refresh_panel():
    """Blender draws a panel again only when the mouse is over it: this is for what changes by itself."""
    global _shown
    now = None
    if current is not None:
        link = current.link
        now = ([(g.name, g.synced != link.revision or g.confirmed < g.sent) for g in link.games if g.ready], link.code,
               [(k, list(v)) for k, v in current.warnings.items()])
    if now == _shown:
        return
    _shown = now
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "UI":
                        region.tag_redraw()


def _tick():
    _refresh_panel()
    if current is None:
        return None
    try:
        done = current.pump()
    except Exception as e:       # a timer that raises is never called again
        current.warnings["GMBlender"] = ["%s: %s" % (type(e).__name__, e)]
        current.reset()
        return 1.0
    return TICK if current.link.games or not done else 0.2


class GMBLENDER_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    port: IntProperty(name="Port", default=PORT, min=1024, max=65535,
                      description="Where games look for Blender. The game has to use the same number")
    everywhere: BoolProperty(name="Let other devices connect", default=False,
                             description="Phones and computers on your network can connect when they give the pairing code. "
                                         "Off: only games on this computer")
    auto: BoolProperty(name="Start with Blender", default=False, description="Open the link by itself when Blender starts")
    image_limit: EnumProperty(name="Largest picture", default="2048",
                              items=[(n, n, "Bigger pictures are sent at this size") for n in ("512", "1024", "2048", "4096")])
    code: StringProperty(name="Pairing code", default="")

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "port")
        col.prop(self, "everywhere")
        col.prop(self, "auto")
        col.prop(self, "image_limit")
        col.operator("gmblender.forget")


def preferences():
    a = bpy.context.preferences.addons.get(__package__)
    return a.preferences if a else None


def start_with_preferences():
    p = preferences()
    if p is None:
        return start()
    if not p.code:
        p.code = new_code()
    return start(p.port, p.everywhere, p.code, load_devices(), save_device, int(p.image_limit))


class GMBLENDER_OT_toggle(bpy.types.Operator):
    bl_idname = "gmblender.toggle"
    bl_label = "Start the Link"
    bl_description = "Opens or closes the live link to your GameMaker game"

    def execute(self, context):
        if current is not None:
            stop()
        elif start_with_preferences() is None:
            self.report({"ERROR"}, problem)
            return {"CANCELLED"}
        return {"FINISHED"}


class GMBLENDER_OT_resend(bpy.types.Operator):
    bl_idname = "gmblender.resend"
    bl_label = "Look at Everything Again"
    bl_description = "Reads the whole scene again and sends what is different"

    @classmethod
    def poll(cls, context):
        return current is not None

    def execute(self, context):
        current.image_sign.clear()
        current.reset()
        return {"FINISHED"}


class GMBLENDER_OT_bake(bpy.types.Operator):
    bl_idname = "gmblender.bake"
    bl_label = "Bake Clips"
    bl_description = "Plays every action of the selected armatures once, so the live clips include constraints and drivers"

    @classmethod
    def poll(cls, context):
        return current is not None and any(o.type == "ARMATURE" for o in context.selected_objects)

    def execute(self, context):
        made = sum(current.bake(context, o) for o in context.selected_objects if o.type == "ARMATURE")
        self.report({"INFO"}, "%d clips" % made)
        return {"FINISHED"}


class GMBLENDER_OT_new_code(bpy.types.Operator):
    bl_idname = "gmblender.new_code"
    bl_label = "New Code"
    bl_description = "Makes another pairing code. Devices that are already paired stay paired"

    def execute(self, context):
        p = preferences()
        p.code = new_code()
        if current is not None:
            current.link.code = p.code
        return {"FINISHED"}


class GMBLENDER_OT_forget(bpy.types.Operator):
    bl_idname = "gmblender.forget"
    bl_label = "Forget Paired Devices"
    bl_description = "Every phone and other computer has to give the pairing code again"

    def execute(self, context):
        with open(devices_file(), "w", encoding="utf-8") as f:
            f.write("[]")
        if current is not None:
            current.link.tokens.clear()
        return {"FINISHED"}


def saved_as(scene):
    """The full path of the .glb this scene was last saved as, or ""."""
    path = _saved.get(scene.session_uid, "")
    if not path and scene.gmblender_file.startswith("//") and bpy.data.filepath:
        path = os.path.normpath(bpy.path.abspath(scene.gmblender_file))
    return path if path and os.path.exists(path) else ""


def remember(scene, path):
    """The .blend gets the path only as seen from itself and without the user's folder: people give their .blend files away."""
    path = os.path.abspath(path)
    _saved[scene.session_uid] = path
    short = ""
    if bpy.data.filepath:
        try:
            short = bpy.path.relpath(path).replace("\\", "/")
        except ValueError:                # on another drive
            pass
    user = os.path.basename(os.path.expanduser("~")).lower()
    scene.gmblender_file = short if short.startswith("//") and user not in short.lower().split("/") else ""


class GMBLENDER_OT_save(bpy.types.Operator):
    bl_idname = "gmblender.save"
    bl_label = "Save for the Game"
    bl_description = "Saves the scene as a .glb and a .json file that the finished game loads without Blender. " \
                     "Choose your project's datafiles folder"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})
    animations: BoolProperty(name="Animations", default=True)

    def invoke(self, context, event):
        self.filepath = saved_as(context.scene) or (os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "scene") + ".glb"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if context.mode != "OBJECT" and context.object is not None:
            bpy.ops.object.mode_set(mode="OBJECT")
        path, warnings = export.save(context, self.filepath, self.animations)
        remember(context.scene, path)
        for w in warnings:
            self.report({"WARNING"}, w)
        self.report({"INFO"}, "Saved %s" % os.path.basename(path))
        return {"FINISHED"}


class GMBLENDER_OT_save_again(bpy.types.Operator):
    bl_idname = "gmblender.save_again"
    bl_label = "Save Again"
    bl_description = "Saves over the files saved last, without asking"

    @classmethod
    def poll(cls, context):
        return bool(saved_as(context.scene))

    def execute(self, context):
        return bpy.ops.gmblender.save("EXEC_DEFAULT", filepath=saved_as(context.scene))


class GMBLENDER_PT_panel(bpy.types.Panel):
    bl_idname = "GMBLENDER_PT_panel"
    bl_label = "GameMaker"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "GameMaker"

    def draw(self, context):
        layout = self.layout
        p = preferences()
        on = current is not None
        layout.operator("gmblender.toggle", text="Stop the Link" if on else "Start the Link",
                        icon="UNLINKED" if on else "LINKED", depress=on)
        if problem and not on:
            col = layout.column()
            col.alert = True
            col.label(text=problem)
        if on:
            link = current.link
            ready = [g for g in link.games if g.ready]
            box = layout.box()
            if not ready:
                box.label(text="Waiting for a game", icon="TIME")
            for g in ready:
                waiting = g.synced != link.revision or g.confirmed < g.sent
                box.label(text="%s (%s)" % (g.name, g.platform or g.address), icon="SORTTIME" if waiting else "CHECKMARK")
            if link.everywhere:
                col = layout.column(align=True)
                col.label(text="Address: %s" % own_address())
                if link.port != PORT:
                    col.label(text="Port: %d" % link.port)
                row = col.row()
                row.label(text="Code: %s %s" % (link.code[:3], link.code[3:]))
                row.operator("gmblender.new_code", text="", icon="FILE_REFRESH")
            row = layout.row(align=True)
            row.operator("gmblender.resend", text="Look Again", icon="FILE_REFRESH")
            row.operator("gmblender.bake", icon="ACTION")
            if current.warnings:
                col = layout.box().column(align=True)
                for name, texts in list(current.warnings.items())[:6]:
                    col.label(text="%s: %s" % (name, "; ".join(texts)), icon="ERROR")
        if p is not None and not on:
            layout.prop(p, "everywhere")
        layout.separator()
        layout.operator("gmblender.save", icon="EXPORT")
        saved = saved_as(context.scene)
        if saved:
            layout.operator("gmblender.save_again", text="Save Again: " + os.path.basename(saved))


classes = (GMBLENDER_Preferences, GMBLENDER_OT_toggle, GMBLENDER_OT_resend, GMBLENDER_OT_bake, GMBLENDER_OT_new_code,
           GMBLENDER_OT_forget, GMBLENDER_OT_save, GMBLENDER_OT_save_again, GMBLENDER_PT_panel)


def _auto_start():
    p = preferences()
    if p is not None and p.auto and current is None:
        start_with_preferences()


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.gmblender_file = StringProperty(name="Saved for the game as", subtype="FILE_PATH")
    if not bpy.app.background:
        bpy.app.timers.register(_auto_start, first_interval=0.5)


def unregister():
    stop()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    del bpy.types.Scene.gmblender_file
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
