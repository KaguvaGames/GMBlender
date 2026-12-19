"""Writes the .yy files of the GMBlender demo project from what is on disk (hand-made GameMaker resources): objects (from
their event .gml files), rooms (ROOMS below), scripts, included files, the .yyp, and the four shaders from their templates.

    python tools/gen_project.py
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = os.path.join(ROOT, "source", "GMBlender_gml")

EV = {"Create_0": (0, 0), "Step_0": (3, 0), "Draw_0": (8, 0), "Draw_64": (8, 64), "CleanUp_0": (12, 0), "Alarm_0": (2, 0), "Alarm_1": (2, 1), "Alarm_2": (2, 2), "Other_3": (7, 3), "Other_68": (7, 68)}
PERSISTENT = {"obj_gmblender", "obj_demo_app"}
KIT_OBJECTS = {"obj_gmblender"}
# room -> objects placed in it (the first room is the start room)
ROOMS = {
    "rm_menu": ["obj_demo_app", "obj_demo_menu"],
    "rm_live": ["obj_demo_live"],
    "rm_connect": ["obj_demo_connect"],
    "rm_game": ["obj_demo_game"],
    "rm_saved": ["obj_demo_saved"],
    "rm_test": ["obj_demo_test"],
}
KIT_SCRIPTS = ["GMBlender", "GMBlender_scene", "GMBlender_draw", "GMBlender_files"]
EXT_SCRIPTS = ["GMglTF_API", "GMglTF_Tools", "GMglTF_web"]
CORE_SCRIPTS = ["ExtensionCore_api", "ExtensionCore_exports"]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text)


def loads_yy(text):
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))


def dumps_yy(obj, indent=0):
    """GameMaker's .yy style: trailing commas, small dicts on one line inside lists."""
    pad = "  " * indent
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        lines = ["{"]
        for k, v in obj.items():
            lines.append('%s  "%s":%s,' % (pad, k, dumps_yy(v, indent + 1)))
        lines.append(pad + "}")
        return "\n".join(lines)
    if isinstance(obj, list):
        if not obj:
            return "[]"
        lines = ["["]
        for v in obj:
            lines.append("%s  %s," % (pad, dumps_yy(v, indent + 1)))
        lines.append(pad + "]")
        return "\n".join(lines)
    return json.dumps(obj)


def gen_objects():
    names = []
    for o in sorted(os.listdir(os.path.join(G, "objects"))):
        d = os.path.join(G, "objects", o)
        evs = []
        for f in sorted(os.listdir(d)):
            if not f.endswith(".gml"):
                continue
            t, n = EV[f[:-4]]
            evs.append('    {"$GMEvent":"v1","%%Name":"","collisionObjectId":null,"eventNum":%d,"eventType":%d,"isDnD":false,"name":"","resourceType":"GMEvent","resourceVersion":"2.0",},' % (n, t))
        write(os.path.join(d, o + ".yy"), '''{
  "$GMObject":"",
  "%%Name":"%s",
  "eventList":[
%s
  ],
  "managed":true,
  "name":"%s",
  "overriddenProperties":[],
  "parent":{
    "name":"%s",
    "path":"folders/%s.yy",
  },
  "parentObjectId":null,
  "persistent":%s,
  "physicsAngularDamping":0.1,
  "physicsDensity":0.5,
  "physicsFriction":0.2,
  "physicsGroup":1,
  "physicsKinematic":false,
  "physicsLinearDamping":0.1,
  "physicsObject":false,
  "physicsRestitution":0.1,
  "physicsSensor":false,
  "physicsShape":1,
  "physicsShapePoints":[],
  "physicsStartAwake":true,
  "properties":[],
  "resourceType":"GMObject",
  "resourceVersion":"2.0",
  "solid":false,
  "spriteId":null,
  "spriteMaskId":null,
  "visible":true,
}''' % (o, "\n".join(evs), o, *(("GMBlender", "GMBlender") if o in KIT_OBJECTS else ("Objects", "Demo/Objects")), "true" if o in PERSISTENT else "false"))
        names.append(o)
    return names


def gen_rooms():
    view = '    {"hborder":32,"hport":720,"hspeed":-1,"hview":720,"inherit":false,"objectId":null,"vborder":32,"visible":false,"vspeed":-1,"wport":1280,"wview":1280,"xport":0,"xview":0,"yport":0,"yview":0,},'
    for r, insts in ROOMS.items():
        tag = r.upper()
        names = ["inst_%s_%d" % (tag, i) for i in range(len(insts))]
        order = "\n".join('    {"name":"%s","path":"rooms/%s/%s.yy",},' % (n, r, r) for n in names)
        il = "\n".join('        {"$GMRInstance":"v4","%%Name":"%s","colour":4294967295,"frozen":false,"hasCreationCode":false,"ignore":false,"imageIndex":0,"imageSpeed":1.0,"inheritCode":false,"inheritedItemId":null,"inheritItemSettings":false,"isDnd":false,"name":"%s","objectId":{"name":"%s","path":"objects/%s/%s.yy",},"properties":[],"resourceType":"GMRInstance","resourceVersion":"2.0","rotation":0.0,"scaleX":1.0,"scaleY":1.0,"x":0.0,"y":0.0,},' % (n, n, o, o, o) for n, o in zip(names, insts))
        write(os.path.join(G, "rooms", r, r + ".yy"), '''{
  "$GMRoom":"v1",
  "%%Name":"%s",
  "creationCodeFile":"",
  "inheritCode":false,
  "inheritCreationOrder":false,
  "inheritLayers":false,
  "instanceCreationOrder":[
%s
  ],
  "isDnd":false,
  "layers":[
    {"$GMRInstanceLayer":"","%%Name":"Instances","depth":0,"effectEnabled":true,"effectType":null,"gridX":32,"gridY":32,"hierarchyFrozen":false,"inheritLayerDepth":false,"inheritLayerSettings":false,"inheritSubLayers":true,"inheritVisibility":true,"instances":[
%s
      ],"layers":[],"name":"Instances","properties":[],"resourceType":"GMRInstanceLayer","resourceVersion":"2.0","userdefinedDepth":false,"visible":true,},
    {"$GMRBackgroundLayer":"","%%Name":"Background","animationFPS":30.0,"animationSpeedType":0,"colour":4280295456,"depth":100,"effectEnabled":true,"effectType":null,"gridX":32,"gridY":32,"hierarchyFrozen":false,"hspeed":0.0,"htiled":false,"inheritLayerDepth":false,"inheritLayerSettings":false,"inheritSubLayers":true,"inheritVisibility":true,"layers":[],"name":"Background","properties":[],"resourceType":"GMRBackgroundLayer","resourceVersion":"2.0","spriteId":null,"stretch":false,"userdefinedAnimFPS":false,"userdefinedDepth":false,"visible":true,"vspeed":0.0,"vtiled":false,"x":0,"y":0,},
  ],
  "name":"%s",
  "parent":{
    "name":"Rooms",
    "path":"folders/Demo/Rooms.yy",
  },
  "parentRoom":null,
  "physicsSettings":{
    "inheritPhysicsSettings":false,
    "PhysicsWorld":false,
    "PhysicsWorldGravityX":0.0,
    "PhysicsWorldGravityY":10.0,
    "PhysicsWorldPixToMetres":0.1,
  },
  "resourceType":"GMRoom",
  "resourceVersion":"2.0",
  "roomSettings":{
    "Height":720,
    "inheritRoomSettings":false,
    "persistent":false,
    "Width":1280,
  },
  "sequenceId":null,
  "views":[
%s
  ],
  "viewSettings":{
    "clearDisplayBuffer":true,
    "clearViewBackground":false,
    "enableViews":false,
    "inheritViewSettings":false,
  },
  "volume":1.0,
}''' % (r, order, il, r, "\n".join([view] * 8)))
    return list(ROOMS)


def gen_scripts():
    names = []
    for s in sorted(os.listdir(os.path.join(G, "scripts"))):
        if not os.path.exists(os.path.join(G, "scripts", s, s + ".gml")):
            continue
        folder = ("ExtensionCore", "folders/ExtensionCore.yy") if s in CORE_SCRIPTS else \
                 ("GMglTF", "folders/GMglTF.yy") if s in EXT_SCRIPTS else \
                 ("GMBlender", "folders/GMBlender.yy") if s in KIT_SCRIPTS else ("Scripts", "folders/Demo/Scripts.yy")
        write(os.path.join(G, "scripts", s, s + ".yy"), '''{
  "$GMScript":"v1",
  "%%Name":"%s",
  "isCompatibility":false,
  "isDnD":false,
  "name":"%s",
  "parent":{"name":"%s","path":"%s",},
  "resourceType":"GMScript",
  "resourceVersion":"2.0",
}''' % (s, s, folder[0], folder[1]))
        names.append(s)
    return names


def gen_shaders():
    names = []
    d0 = os.path.join(G, "shaders")
    if not os.path.isdir(d0):
        return names
    for s in sorted(os.listdir(d0)):
        if not os.path.exists(os.path.join(d0, s, s + ".vsh")):
            continue
        write(os.path.join(d0, s, s + ".yy"), '''{
  "$GMShader":"",
  "%%Name":"%s",
  "name":"%s",
  "parent":{"name":"GMBlender","path":"folders/GMBlender.yy",},
  "resourceType":"GMShader",
  "resourceVersion":"2.0",
  "type":1,
}''' % (s, s))
        names.append(s)
    return names


def make_shaders():
    """The four shaders: plain, skinned, shape keys, both. Template lines between //#SKIN or //#MORPH and //#END belong to
    the shaders with that feature; @A to @D and @a to @d are the attribute numbers of the shape keys."""
    t = {e: open(os.path.join(ROOT, "tools", "templates", "blender." + e), encoding="utf-8").read() for e in ("vsh", "fsh")}
    for name, skin, morph in (("static", 0, 0), ("skinned", 1, 0), ("morph", 0, 1), ("morph_skinned", 1, 1)):
        for e, text in t.items():
            out, keep = [], True
            for line in text.split("\n"):
                if line.strip() in ("//#SKIN", "//#MORPH"):
                    keep = bool(skin if line.strip() == "//#SKIN" else morph)
                elif line.strip() == "//#END":
                    keep = True
                elif keep:
                    out.append(line)
            text = "\n".join(out)
            for i in range(4):
                text = text.replace("@" + "ABCD"[i], str(2 + skin + i)).replace("@" + "abcd"[i], str(1 + skin + i))
            s = "sh_blender_" + name
            write(os.path.join(G, "shaders", s, s + "." + e), text)


def main():
    make_shaders()
    objs = gen_objects()
    rooms = gen_rooms()
    scripts = gen_scripts()
    shaders = gen_shaders()
    res = [("ExtensionCore", "extensions/ExtensionCore/ExtensionCore.yy"), ("GMglTF", "extensions/GMglTF/GMglTF.yy"), ("GMBlenderLink", "extensions/GMBlenderLink/GMBlenderLink.yy")]
    res += [(s, "scripts/%s/%s.yy" % (s, s)) for s in scripts]
    res += [(s, "shaders/%s/%s.yy" % (s, s)) for s in shaders]
    res += [(o, "objects/%s/%s.yy" % (o, o)) for o in objs]
    res += [(r, "rooms/%s/%s.yy" % (r, r)) for r in rooms]
    inc = []
    dd = os.path.join(G, "datafiles")
    for base, _dirs, files in os.walk(dd):
        for f in sorted(files):
            rel = os.path.relpath(base, G).replace("\\", "/")
            inc.append((f, rel))
    inc.sort(key=lambda x: (x[1], x[0]))
    folders = [("ExtensionCore", "folders/ExtensionCore.yy"), ("GMglTF", "folders/GMglTF.yy"), ("GMBlender", "folders/GMBlender.yy"), ("Demo", "folders/Demo.yy"),
               ("Objects", "folders/Demo/Objects.yy"), ("Rooms", "folders/Demo/Rooms.yy"), ("Scripts", "folders/Demo/Scripts.yy"),
               ]
    yyp = '''{
  "$GMProject":"v1",
  "%%Name":"GMBlender",
  "AudioGroups":[
    {"$GMAudioGroup":"v1","%%Name":"audiogroup_default","exportDir":"","name":"audiogroup_default","resourceType":"GMAudioGroup","resourceVersion":"2.0","targets":-1,},
  ],
  "configs":{"children":[],"name":"Default",},
  "defaultScriptType":0,
  "Folders":[
%s
  ],
  "ForcedPrefabProjectReferences":[],
  "IncludedFiles":[
%s
  ],
  "isEcma":false,
  "LibraryEmitters":[],
  "MetaData":{
    "IDEVersion":"2024.14.4.222",
  },
  "name":"GMBlender",
  "resources":[
%s
  ],
  "resourceType":"GMProject",
  "resourceVersion":"2.0",
  "RoomOrderNodes":[
%s
  ],
  "templateType":"game",
  "TextureGroups":[
    {"$GMTextureGroup":"","%%Name":"Default","autocrop":true,"border":2,"compressFormat":"bz2","customOptions":"","directory":"","groupParent":null,"isScaled":true,"loadType":"default","mipsToGenerate":0,"name":"Default","resourceType":"GMTextureGroup","resourceVersion":"2.0","targets":-1,},
  ],
}''' % ("\n".join('    {"$GMFolder":"","%%Name":"%s","folderPath":"%s","name":"%s","resourceType":"GMFolder","resourceVersion":"2.0",},' % (n, p, n) for n, p in folders),
        "\n".join('    {"$GMIncludedFile":"","%%Name":"%s","CopyToMask":-1,"filePath":"%s","name":"%s","resourceType":"GMIncludedFile","resourceVersion":"2.0",},' % (f, p, f) for f, p in inc),
        "\n".join('    {"id":{"name":"%s","path":"%s",},},' % (n, p) for n, p in res),
        "\n".join('    {"roomId":{"name":"%s","path":"rooms/%s/%s.yy",},},' % (r, r, r) for r in rooms))
    write(os.path.join(G, "GMBlender.yyp"), yyp)
    print("ok: %d resources, %d included files" % (len(res), len(inc)))


if __name__ == "__main__":
    main()
