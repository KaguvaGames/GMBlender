"""Puts tests/film.py's two pictures together: python film_join.py <folder>. It reads them from its input."""
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
W, H = 1280, 720
BAR = 34


def font(size, bold=True):
    for name in (("seguisb.ttf",) if bold else ("segoeui.ttf",)) + ("Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


BIG, SMALL, HEAD = font(34), font(17, False), font(17)
read = sys.stdin.buffer
while True:
    head = read.read(40)
    if len(head) < 40:
        break
    n, length, gw, gh, rx, ry, rw, rh, ww, wh = struct.unpack("<10i", head)
    title, about, shot = read.read(length).decode().split("\n")
    game = Image.frombytes("RGBA", (gw, gh), read.read(gw * gh * 4)).convert("RGB")
    with Image.open(shot) as i:
        window = i.convert("RGB")
    os.remove(shot)
    # Blender's window as wide as its half; the game exactly beside the 3D view
    k = W / 2 / window.width
    left = window.resize((W // 2, round(window.height * k)), Image.LANCZOS)
    top = round((window.height - (ry + rh) * window.height / wh) * k)
    view = round(rh * window.height / wh * k)
    page = Image.new("RGB", (W, H), (24, 24, 26))
    page.paste(left, (0, BAR))
    page.paste(game.resize((W // 2, view), Image.LANCZOS), (W // 2, BAR + top))
    d = ImageDraw.Draw(page)
    d.rectangle((0, 0, W, BAR - 1), (24, 24, 26))
    if top > 2:
        d.rectangle((W // 2, BAR, W, BAR + top - 1), (38, 38, 42))
    d.rectangle((W // 2 - 1, 0, W // 2, H), (12, 12, 13))
    d.text((W // 4, BAR // 2), "Blender", (245, 160, 70), HEAD, "mm")
    d.text((W * 3 // 4, BAR // 2), "The game, running in GameMaker", (130, 225, 150), HEAD, "mm")
    # the words, over the seam at the bottom
    wide = max(d.textlength(title, BIG), d.textlength(about, SMALL)) + 56
    box = Image.new("L", (W, H), 0)
    ImageDraw.Draw(box).rounded_rectangle((W / 2 - wide / 2, H - (96 if about else 72), W / 2 + wide / 2, H - 14), 14, 225)
    page.paste((20, 20, 24), (0, 0, W, H), box)
    d.text((W // 2, H - (66 if about else 43)), title, (255, 255, 255), BIG, "mm")
    if about:
        d.text((W // 2, H - 34), about, (190, 192, 200), SMALL, "mm")
    page.save(os.path.join(OUT, "%04d.jpg" % n), quality=94)
