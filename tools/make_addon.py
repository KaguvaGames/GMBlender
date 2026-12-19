"""Makes the add-on's download, gmblender_link-<version>.zip: Blender installs it as it is (Edit > Preferences > Get Extensions,
the arrow at the top right, Install from Disk; or drop the file on Blender's window).

    python tools/make_addon.py [output folder]          the folder "output" when none is given
"""
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "blender_addon", "gmblender_link")
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "output")

with open(os.path.join(SOURCE, "blender_manifest.toml"), encoding="utf-8") as f:
    version = re.search(r'^version = "([^"]+)"', f.read(), re.M)[1]
names = sorted(n for n in os.listdir(SOURCE) if n.endswith(".py")) + ["LICENSE", "blender_manifest.toml"]
os.makedirs(out, exist_ok=True)
path = os.path.join(out, "gmblender_link-%s.zip" % version)
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    for n in names:
        # a fixed date: the same sources give the same file
        info = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        with open(os.path.join(SOURCE, n), "rb") as f:
            z.writestr(info, f.read().replace(b"\r\n", b"\n"))
print(path)
