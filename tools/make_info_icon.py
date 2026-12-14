"""Make kit/info.png: the queue button crop with its document icon swapped for an "i".

    python tools/make_info_icon.py
The button face is rebuilt from the surrounding face pixels (normalized blur), then a black
"i" is drawn in the same chunky style as the other shell icons.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

KIT = os.path.join(os.path.dirname(__file__), "..", "media_downloader", "kit")


def main():
    im = Image.open(os.path.join(KIT, "queue.png")).convert("RGBA")
    a = np.asarray(im).astype(float)
    h, w = a.shape[:2]
    cx, cy, r = 67.5, 67, 49                           # inner face of the ring
    yy, xx = np.mgrid[:h, :w]
    face = (xx - cx) ** 2 + (yy - cy) ** 2 < r * r
    lum = a[..., :3] @ [0.3, 0.59, 0.11]
    icon = face & (lum < 150)
    icon = ndimage.binary_dilation(icon, iterations=2) & face
    out = a.copy()
    # diffuse the surrounding face colours into the hole (repeated local averaging)
    for _ in range(400):
        for c in range(3):
            blur = ndimage.uniform_filter(out[..., c], 3)
            out[..., c] = np.where(icon, blur, a[..., c])
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")
    # Y2K pixel-art "i" in a pixel ring, built from square blocks like the stats icon
    GRID = ["..#####..",
            ".#.....#.",
            "#...#...#",
            "#.......#",
            "#...#...#",
            "#...#...#",
            "#..###..#",
            ".#.....#.",
            "..#####.."]
    S = 4
    cell, gap = 9, 1.6                                     # crop pixels
    big = Image.new("L", (w * S, h * S), 0)
    d = ImageDraw.Draw(big)
    n = len(GRID)
    x0, y0 = cx - n * cell / 2, cy - n * cell / 2
    for j, row in enumerate(GRID):
        for i, ch in enumerate(row):
            if ch == "#":
                x, y = x0 + i * cell, y0 + j * cell
                d.rectangle([(x + gap / 2) * S, (y + gap / 2) * S, (x + cell - gap / 2) * S, (y + cell - gap / 2) * S], fill=255)
    mask = big.resize((w, h), Image.LANCZOS)
    ink = Image.new("RGBA", (w, h), (8, 14, 16, 255))
    img.paste(ink, (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))


if __name__ == "__main__":
    main()
