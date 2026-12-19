"""Draws packaging/icon.png (1024 px), the standalone app's icon: a record on a tile, in the
Bare skin's colours. PyInstaller makes the Windows .ico and the macOS .icns from it.
python packaging/make_icon.py
"""
import os

from PIL import Image, ImageDraw

SIZE, SCALE = 1024, 4                     # drawn 4x larger, then scaled down (smooth edges)
ACID, INK, PAPER, GROOVE = "#d7ff1e", "#000000", "#f2f2ee", "#2b2b2b"


def draw():
    n = SIZE * SCALE
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = round(n * 0.09)                 # macOS-style margin around the tile
    d.rounded_rectangle([pad, pad, n - pad, n - pad], radius=round(n * 0.2), fill=PAPER,
                        outline=INK, width=round(n * 0.022))
    c, r = n / 2, n * 0.33

    def circle(radius, **kw):
        d.ellipse([c - radius, c - radius, c + radius, c + radius], **kw)

    circle(r, fill=INK)
    for k in range(5):                    # grooves
        circle(r * (0.9 - k * 0.09), outline=GROOVE, width=round(n * 0.004))
    circle(r * 0.38, fill=ACID)           # the label
    circle(r * 0.06, fill=INK)            # the spindle hole
    return img.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    draw().save(out, optimize=True)
    print(out)
