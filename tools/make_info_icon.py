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
    # flat black pictogram of the XP-era info badge: a black disc with a serif "i" cut out,
    # same ink as the shell's other icons
    S = 4
    W, H = w * S, h * S
    R = 30 * S
    X, Y = cx * S, cy * S
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([X - R, Y - R, X + R, Y + R], fill=255)
    d.ellipse([X - 5.4 * S, Y - 22 * S, X + 5.4 * S, Y - 11.2 * S], fill=0)        # dot
    d.rectangle([X - 4.8 * S, Y - 6 * S, X + 4.8 * S, Y + 15 * S], fill=0)          # stem
    d.rectangle([X - 9.5 * S, Y - 7 * S, X + 4.8 * S, Y - 2.6 * S], fill=0)         # top serif
    d.rectangle([X - 10 * S, Y + 13 * S, X + 10 * S, Y + 18 * S], fill=0)           # base
    mask = m.resize((w, h), Image.LANCZOS)
    img.paste(Image.new("RGBA", (w, h), (8, 14, 16, 255)), (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))
    return
    img.paste(ink, (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))


if __name__ == "__main__":
    main()
