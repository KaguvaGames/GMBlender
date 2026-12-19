"""Writes docs/API.md from the comments above the kit's functions, so the two can't drift apart."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "source", "GMBlender_gml", "scripts")
FILES = [("The link", "GMBlender"), ("The saved scene", "GMBlender_files"), ("The scene", "GMBlender_scene"), ("Drawing", "GMBlender_draw")]

out = ["# Functions", "", "Made by `tools/make_api.py` from the comments in the scripts. Objects are structs: read `name`, `uid`, `kind`, `groups`",
       "and `shown` from them, and use the functions for the rest. Positions are GameMaker's: Blender's (x, y, z) is (x, -y, z).", ""]
names = []
for title, name in FILES:
    lines = open(os.path.join(SCRIPTS, name, name + ".gml"), encoding="utf-8").read().split("\n")
    out += ["## " + title, ""]
    note = []
    for line in lines:
        if line.startswith("///"):
            note.append(line[3:])
            continue
        m = re.match(r"function (blender_\w+)\(", line)
        if m:
            if not any("@func" in n for n in note):
                raise SystemExit("%s has no @func line" % m[1])
            names.append(m[1])
            part = None
            for n in note:
                t = n.strip()
                tag = re.match(r"@(func|desc|param|returns)\s*(.*)", t)
                if tag:
                    part, text = tag[1], tag[2]
                    if part == "func":
                        out += ["### `%s`" % text, ""]
                    elif part == "desc":
                        out.append(text)
                    elif part == "param":
                        p = re.match(r"\{([^}]*)\}\s*(\[?\w+\]?(?:, \w+)*)\s*(.*)", text)
                        if out[-1] and not out[-1].startswith(("- ", "  ")):
                            out.append("")
                        out.append("- `%s` (%s) %s" % (p[2], p[1].replace("|", " or "), p[3]))
                    else:
                        if out[-1]:
                            out.append("")
                        out.append("Returns: " + re.sub(r"^\{([^}]*)\}", r"(\1)", text))
                elif part == "param" and n.startswith("   ") and re.match(r"\w+  ", t):
                    k, v = t.split(None, 1)
                    out.append("  - `%s`: %s" % (k, v))
                else:
                    out.append(("  " if part == "param" else "") + t)
            out.append("")
        note = []
open(os.path.join(ROOT, "docs", "API.md"), "w", encoding="utf-8", newline="\n").write("\n".join(out).rstrip() + "\n")
print(len(names), "functions")
