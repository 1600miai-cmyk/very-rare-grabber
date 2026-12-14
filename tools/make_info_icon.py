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
    # draw the "i" at 4x and shrink, for smooth edges like the art
    S = 4
    big = Image.new("L", (w * S, h * S), 0)
    d = ImageDraw.Draw(big)
    ix = cx * S
    sw = 13 * S                                            # stroke width
    d.rectangle([ix - sw / 2, (cy - 30) * S, ix + sw / 2, (cy - 30) * S + sw], fill=255)        # dot
    d.rectangle([ix - sw / 2, (cy - 12) * S, ix + sw / 2, (cy + 26) * S], fill=255)              # stem
    d.rectangle([ix - sw / 2 - 7 * S, (cy - 12) * S, ix + sw / 2, (cy - 12) * S + 6 * S], fill=255)   # top serif
    d.rectangle([ix - sw / 2 - 7 * S, (cy + 20) * S, ix + sw / 2 + 7 * S, (cy + 26) * S], fill=255)   # base
    mask = big.resize((w, h), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.3))
    ink = Image.new("RGBA", (w, h), (8, 14, 16, 255))
    img.paste(ink, (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))


if __name__ == "__main__":
    main()
