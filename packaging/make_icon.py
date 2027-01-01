"""Draws packaging/icon.png (1024 px), the standalone app's icon: M over A in Cyberwave 2000 (HipFonts),
black on fluorescent orange. PyInstaller makes the Windows .ico and the macOS .icns from it; icon.svg is
the same drawing. The letters are outlines (LETTERS) because the font itself isn't in the repository:
the maintainer's brand script writes this file from it.
python packaging/make_icon.py
"""
import os
import re

from PIL import Image, ImageChops, ImageDraw

SIZE, SCALE = 1024, 4                     # drawn 4x larger, then scaled down (smooth edges)
ORANGE, INK = "#FF5F1F", "#000000"
PAD, RADIUS, EDGE = 0.09, 0.2, 0.022      # macOS-style margin around the tile, its corners, its black edge
LETTERS = (                               # M over A, in SIZE x SIZE coordinates
    "M264.55 424.81C264.55 424.81 264.55 279.95 264.55 279.95C264.55 251.78 283.84 234.02 308.65 234.02"
    "C308.65 234.02 688.4 234.02 688.4 234.02C726.38 234.02 759.45 256.68 759.45 296.49"
    "C759.45 296.49 759.45 424.81 759.45 424.81C759.45 440.73 749.96 452.07 735.26 452.07"
    "C735.26 452.07 730.05 452.07 730.05 452.07C715.66 452.07 706.16 440.73 706.16 424.81"
    "C706.16 424.81 706.16 348.25 706.16 348.25C706.16 305.68 689.93 288.22 639.71 288.22"
    "C639.71 288.22 602.96 288.22 602.96 288.22C550.28 288.22 536.81 306.29 536.81 346.41"
    "C536.81 346.41 536.81 424.81 536.81 424.81C536.81 440.73 527.31 452.07 512.92 452.07"
    "C512.92 452.07 507.41 452.07 507.41 452.07C493.01 452.07 483.52 440.73 483.52 424.81"
    "C483.52 424.81 483.52 319.77 483.52 319.77C483.52 303.23 475.86 293.43 460.55 293.43"
    "C460.55 293.43 454.42 293.43 454.42 293.43C444.01 293.43 438.19 296.49 432.07 302.62"
    "C432.07 302.62 409.71 324.97 409.71 324.97C400.83 333.85 396.24 336.92 378.78 339.06"
    "C378.78 339.06 347.24 343.35 347.24 343.35C320.29 347.02 317.84 351.92 317.84 372.75"
    "C317.84 372.75 317.84 424.81 317.84 424.81C317.84 440.73 308.34 452.07 293.95 452.07"
    "C293.95 452.07 288.44 452.07 288.44 452.07C274.04 452.07 264.55 440.73 264.55 424.81ZM582.28 686.17"
    "C607.7 686.17 620.87 673.3 620.87 654.01C620.87 634.1 607.7 619.4 582.28 619.4"
    "C582.28 619.4 440.18 619.4 440.18 619.4C417.52 619.4 402.21 634.72 402.21 654.01"
    "C402.21 673.3 416.6 686.17 440.18 686.17C440.18 686.17 582.28 686.17 582.28 686.17ZM674.77 640.23"
    "C674.77 640.23 674.77 747.42 674.77 747.42C674.77 772.84 657.62 789.99 630.98 789.99"
    "C630.98 789.99 555.03 789.99 555.03 789.99C544 789.99 533.9 785.39 525.63 776.51"
    "C525.63 776.51 499.9 748.34 499.9 748.34C489.49 737 479.08 733.94 456.11 733.94"
    "C430.08 733.94 424.26 737.31 416.3 748.34C416.3 748.34 406.8 762.73 406.8 762.73"
    "C393.63 781.72 387.51 789.99 372.5 789.99C355.66 789.99 349.23 776.2 349.23 754.15"
    "C349.23 754.15 349.23 632.88 349.23 632.88C349.23 593.68 372.81 571.93 421.5 571.93"
    "C421.5 571.93 602.5 571.93 602.5 571.93C659.15 571.93 674.77 585.72 674.77 640.23Z")


def polygons(d, steps=16):
    """Path data (absolute M, L, Q, C, Z) -> closed polygons, each curve as `steps` short lines."""
    polys, cur, pos = [], [], (0.0, 0.0)
    for cmd, args in re.findall(r"([MLQCZ])([^MLQCZ]*)", d):
        v = [float(t) for t in args.split()]
        if cmd == "M":
            if cur:
                polys.append(cur)
            pos = (v[0], v[1])
            cur = [pos]
        elif cmd == "L":
            pos = (v[0], v[1])
            cur.append(pos)
        elif cmd in "QC":
            pts = [pos] + [(v[i], v[i + 1]) for i in range(0, len(v), 2)]
            for i in range(1, steps + 1):
                t = i / steps
                p = pts
                while len(p) > 1:                 # de Casteljau
                    p = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(p, p[1:])]
                cur.append(p[0])
            pos = pts[-1]
        elif cur:                                 # Z
            polys.append(cur)
            cur = []
    if cur:
        polys.append(cur)
    return polys


def mask(d, width, height, scale=SCALE):
    """The outlines filled, nonzero winding as in fonts, as a mode "L" mask `scale` times larger."""
    size = (round(width * scale), round(height * scale))
    plus, minus = Image.new("L", size, 0), Image.new("L", size, 0)
    for poly in polygons(d):
        if len(poly) < 3:
            continue
        area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))
        m = Image.new("L", size, 0)
        ImageDraw.Draw(m).polygon([(x * scale, y * scale) for x, y in poly], fill=1)
        if area > 0:
            plus = ImageChops.add(plus, m)
        else:
            minus = ImageChops.add(minus, m)
    return ImageChops.difference(plus, minus).point(lambda c: 255 if c else 0)


def draw():
    n = SIZE * SCALE
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = round(n * PAD)
    d.rounded_rectangle([pad, pad, n - pad, n - pad], radius=round(n * RADIUS), fill=ORANGE, outline=INK,
                        width=round(n * EDGE))
    img.paste((0, 0, 0, 255), (0, 0, n, n), mask(LETTERS, SIZE, SIZE))
    return img.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    draw().save(out, optimize=True)
    print(out)
