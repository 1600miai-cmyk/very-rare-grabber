"""Find the drawn outline circle of each round button crop (OLED: thin cyan rings) and
write rings.json (crop pixels: centre x, centre y, outer radius) next to the crops.

    python tools/find_rings.py media_downloader/kit/oled
"""
import json
import os
import sys

import numpy as np
from PIL import Image

NAMES = ("minimize", "close", "info", "stats")


def ring(path: str):
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    lit = (a[..., 1] > 120) & (a[..., 3] > 128)
    h, w = lit.shape
    ang = np.linspace(0, 2 * np.pi, 180, endpoint=False)
    best = (0, w / 2, h / 2, min(w, h) / 2 - 3)
    for cx in np.arange(w / 2 - 5, w / 2 + 5.01, 0.5):
        for cy in np.arange(h / 2 - 5, h / 2 + 5.01, 0.5):
            for r in np.arange(min(w, h) / 2 - 1, min(w, h) * 0.3, -0.5):
                xs = np.round(cx + r * np.cos(ang)).astype(int)
                ys = np.round(cy + r * np.sin(ang)).astype(int)
                ok = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
                score = lit[ys[ok], xs[ok]].sum()
                if score > best[0] or (score == best[0] and r > best[3]):
                    best = (score, cx, cy, r)
    # outer edge of the line: step out from the best circle while it stays mostly lit
    _, cx, cy, r = best
    while True:
        xs = np.round(cx + (r + 0.5) * np.cos(ang)).astype(int)
        ys = np.round(cy + (r + 0.5) * np.sin(ang)).astype(int)
        ok = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        if ok.sum() < len(ang) or lit[ys, xs].mean() < 0.5:
            break
        r += 0.5
    return [round(float(cx), 1), round(float(cy), 1), round(float(r) + 1.0, 1)]


def clean(path: str, cx: float, cy: float, r: float):
    """Black-face themes (OLED): inside the outline, anything dim becomes pure black, so
    every button reads like the settings one (no dark patch behind a logo)."""
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).copy()
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    inside = (xx - cx) ** 2 + (yy - cy) ** 2 < (r - 5) ** 2
    dim = a[..., :3].max(axis=2) < 48
    a[inside & dim, :3] = 0
    Image.fromarray(a).save(path)


if __name__ == "__main__":
    folder = sys.argv[1]
    out = {n: ring(os.path.join(folder, n + ".png")) for n in NAMES
           if os.path.exists(os.path.join(folder, n + ".png"))}
    for n, (cx, cy, r) in out.items():
        a = np.asarray(Image.open(os.path.join(folder, n + ".png")).convert("RGB")).astype(float)
        if np.median(a) < 30:                       # a black face: clean it
            clean(os.path.join(folder, n + ".png"), cx, cy, r)
    with open(os.path.join(folder, "rings.json"), "w") as f:
        json.dump(out, f)
    print(out)
