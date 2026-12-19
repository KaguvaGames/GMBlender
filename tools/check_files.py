"""Fails when a file we hand out holds a path of somebody's computer, such as their user folder with the account's name.
It looks inside: a packed .blend is unpacked first, and so is every file of a .zip.

    python tools/check_files.py [files]          the sample, the demo's scene files and the add-on's zip when none are given

Unpacking a .blend needs Python's zstandard (Blender's own Python has it), Python 3.14, or Node 22.15 on the PATH."""
import glob
import io
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATHS = re.compile(rb"(?i)[\\/]users[\\/]|/home/|[\\/]documents and settings[\\/]|[a-z]:[\\/][\w .-]{3,}[\\/]")
ZSTD = b"\x28\xb5\x2f\xfd"


def unzstd(data):
    try:
        from compression import zstd
        return zstd.decompress(data)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data), read_across_frames=True).read()
    except ImportError:
        pass
    js = "process.stdout.write(require('zlib').zstdDecompressSync(require('fs').readFileSync(0)))"
    return subprocess.run(["node", "-e", js], input=data, stdout=subprocess.PIPE, check=True).stdout


def find(name, data):
    """[(where, the text around the path)]"""
    if data[:4] == ZSTD:
        data = unzstd(data)
    if name.endswith(".blend") and data[:7] != b"BLENDER":
        raise ValueError(name + ": can't be read as a .blend file")
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return [hit for n in z.namelist() for hit in find(name + "/" + n, z.read(n))]
    return [(name, re.sub(rb"[^ -~]+", b" ", data[max(0, m.start() - 4):m.end() + 40]).decode()) for m in PATHS.finditer(data)]


def check(files):
    hits = []
    for f in files:
        with open(f, "rb") as h:
            hits += find(os.path.basename(f), h.read())
    return hits


if __name__ == "__main__":
    data = os.path.join(ROOT, "source", "GMBlender_gml", "datafiles")
    files = sys.argv[1:] or [os.path.join(ROOT, "samples", n) for n in ("island.blend", "island.png")] \
        + [os.path.join(data, n) for n in ("island.glb", "island.json")] + glob.glob(os.path.join(ROOT, "output", "gmblender_link-*.zip"))
    bad = check(files)
    for where, text in bad:
        print("PATH in %s: %r" % (where, text))
    print("check_files: %d files, %d paths" % (len(files), len(bad)))
    sys.exit(1 if bad else 0)
