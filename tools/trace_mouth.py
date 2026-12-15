"""Trace the black mouth of kit/shell.png into the MOUTH points used by skin_kit.py.

    python tools/trace_mouth.py media_downloader/kit/shell.png [media_downloader/kit/mouth.json]
"""
import math
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

CX, CY = 627, 640
BUTTONS = [((129, 521), 68), ((129, 657), 68)]   # the two round side buttons


def trace(path: str, n: int = 240, grow: float = 1.5):
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    lum = a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11
    # the mouth: dark opaque pixels, or (newer shells) the see-through hole and its soft inner shadow
    dark = ((a[..., 3] > 200) & (lum < 60)) | (a[..., 3] < 250)
    if a[CY, CX, 3] < 10:          # see-through mouth: its edge is where the art starts
        dark = a[..., 3] < 250     # (a black shell, OLED, must not join the mouth)
    yy, xx = np.mgrid[:dark.shape[0], :dark.shape[1]]
    for (bx, by), r in BUTTONS:
        dark &= (xx - bx) ** 2 + (yy - by) ** 2 > r * r
    lab, _ = ndimage.label(dark)
    mouth = lab == lab[CY, CX]
    disk = lambda r: (np.add.outer(np.arange(-r, r + 1) ** 2, np.arange(-r, r + 1) ** 2) <= r * r)  # noqa: E731
    mouth = ndimage.binary_opening(mouth, disk(5))
    mouth = ndimage.binary_fill_holes(mouth)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        dx, dy = math.cos(t), math.sin(t)
        r = 0.0
        while True:
            x, y = CX + dx * (r + 0.5), CY + dy * (r + 0.5)
            if not mouth[int(round(y)), int(round(x))]:
                break
            r += 0.5
        pts.append(r + grow)
    # light smoothing of the radius around the loop
    rs = np.array(pts)
    rs = (np.roll(rs, 1) + 2 * rs + np.roll(rs, -1)) / 4
    return [(round(CX + math.cos(2 * math.pi * i / n) * r, 1), round(CY + math.sin(2 * math.pi * i / n) * r, 1))
            for i, r in enumerate(rs)]


if __name__ == "__main__":
    pts = trace(sys.argv[1])
    if len(sys.argv) > 2:                     # write the theme's mouth.json
        import json
        with open(sys.argv[2], "w") as f:
            json.dump(pts, f)
        sys.exit()
    rows = [", ".join(f"({x}, {y})" for x, y in pts[i:i + 6]) for i in range(0, len(pts), 6)]
    print("MOUTH = (  # the black mouth of the shell, traced from shell.png by tools/trace_mouth.py\n    "
          + ",\n    ".join(rows) + ",\n)")
