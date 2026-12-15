"""Make kit/info.png: the top side button (cut from shell.png) with its document icon swapped for the Very Rare logo.

    python tools/make_info_icon.py [theme folder, default media_downloader/kit]
The button face is rebuilt from the surrounding face pixels (normalized blur), then a black
"i" is drawn in the same chunky style as the other shell icons.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

KIT = os.path.join(os.path.dirname(__file__), "..", "media_downloader", "kit")


def main():
    import sys
    global KIT
    if len(sys.argv) > 1:
        KIT = sys.argv[1]
    import json
    with open(os.path.join(os.path.dirname(__file__), "..", "media_downloader", "kit", "layout.json")) as f:
        x, y, w, h = json.load(f)["queue"]          # the top side button, cut from the shell
    im = Image.open(os.path.join(KIT, "shell.png")).convert("RGBA").crop((x, y, x + w, y + h))
    a = np.asarray(im).astype(float)
    h, w = a.shape[:2]
    cx, cy, r = 67.5, 67, 49                           # inner face of the ring
    yy, xx = np.mgrid[:h, :w]
    face = (xx - cx) ** 2 + (yy - cy) ** 2 < r * r
    # the face colour (most of the face) and the icon (whatever stands out from it), so it
    # works for black icons on a light face and light icons on a black face (OLED)
    ring = face & ((xx - cx) ** 2 + (yy - cy) ** 2 > (r - 6) ** 2)
    bg = np.median(a[ring][:, :3], axis=0)
    dist = np.linalg.norm(a[..., :3] - bg, axis=2)
    icon = face & (dist > 90)
    ink = tuple(int(v) for v in np.median(a[icon][:, :3], axis=0)) if icon.any() else (8, 14, 16)
    if np.mean(ink) < 60:
        ink = (8, 14, 16)              # the black of the other shells' icons
    icon = ndimage.binary_dilation(icon, iterations=2) & face
    out = a.copy()
    # diffuse the surrounding face colours into the hole (repeated local averaging)
    for _ in range(400):
        for c in range(3):
            blur = ndimage.uniform_filter(out[..., c], 3)
            out[..., c] = np.where(icon, blur, a[..., c])
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")
    # The Very Rare logo (molecule: hub + four balls on sticks), redrawn as clean vectors in the
    # same black ink as the shell's other icons. Coordinates measured from the logo image.
    HUB, NODES = (224, 222, 52), [(224, 57, 37), (421, 153, 97), (59, 267, 41), (224, 422, 94)]
    STICK = 26
    x_min, x_max, y_min, y_max = 18, 518, 20, 516
    k = 66 / (x_max - x_min)                                # logo width on the button (crop px)
    S = 4
    W, H = w * S, h * S
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    ox = cx - (x_min + x_max) / 2 * k + 1                   # centre the logo on the face
    oy = cy - (y_min + y_max) / 2 * k
    P = lambda x, y: ((ox + x * k) * S, (oy + y * k) * S)   # noqa: E731
    for x, y, r in NODES:
        d.line([P(HUB[0], HUB[1]), P(x, y)], fill=255, width=round(STICK * k * S))
    for x, y, r in [HUB, *NODES]:
        (px, py), rr = P(x, y), r * k * S
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=255)
    mask = m.resize((w, h), Image.LANCZOS)
    img.paste(Image.new("RGBA", (w, h), (*ink, 255)), (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))


if __name__ == "__main__":
    main()
