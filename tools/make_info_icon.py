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
    # Windows XP-era info badge: glossy blue sphere, white serif "i", soft gloss on top
    S = 4
    W, H = w * S, h * S
    R = 31 * S                                             # badge radius (crop px * S)
    X, Y = cx * S, cy * S
    yy2, xx2 = np.mgrid[:H, :W]
    dist = np.hypot(xx2 - X, yy2 - Y) / R
    inside = dist <= 1
    # body: light blue at the top-left to deep blue at the bottom-right
    t = np.clip(((xx2 - X) * 0.35 + (yy2 - Y)) / (2 * R) + 0.5, 0, 1)
    top, bot = np.array([96, 170, 255]), np.array([10, 52, 170])
    body = top[None, None] * (1 - t[..., None]) + bot[None, None] * t[..., None]
    # rim darkening and a bright lower glow (XP "bubble" light)
    body *= (1 - 0.35 * np.clip(dist - 0.75, 0, 1) / 0.25)[..., None]
    glow = np.clip(1 - np.hypot(xx2 - X, yy2 - (Y + 0.55 * R)) / (0.75 * R), 0, 1) ** 2
    body += glow[..., None] * np.array([40, 120, 120])
    alpha = np.clip((1 - dist) * R / (1.2 * S), 0, 1)       # anti-aliased edge
    badge = np.dstack([body.clip(0, 255), alpha * 255]).astype(np.uint8)
    layer = Image.fromarray(badge, "RGBA")
    # thin dark outline
    d = ImageDraw.Draw(layer)
    d.ellipse([X - R, Y - R, X + R, Y + R], outline=(6, 30, 110, 255), width=int(1.6 * S))
    # white serif "i"
    d.ellipse([X - 5.2 * S, Y - 22 * S, X + 5.2 * S, Y - 11.6 * S], fill=(255, 255, 255, 255))
    d.rectangle([X - 4.6 * S, Y - 6 * S, X + 4.6 * S, Y + 15 * S], fill=(255, 255, 255, 255))
    d.rectangle([X - 9 * S, Y - 7 * S, X + 4.6 * S, Y - 3 * S], fill=(255, 255, 255, 255))
    d.rectangle([X - 9.5 * S, Y + 13 * S, X + 9.5 * S, Y + 18 * S], fill=(255, 255, 255, 255))
    # glossy highlight on the top half
    gloss = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(gloss)
    gd.ellipse([X - 0.78 * R, Y - 0.93 * R, X + 0.78 * R, Y - 0.12 * R], fill=210)
    gloss = gloss.filter(ImageFilter.GaussianBlur(2 * S))
    g = np.asarray(gloss).astype(float) / 255 * np.clip(1 - (yy2 - (Y - R)) / R, 0, 1) * inside
    arr = np.asarray(layer).astype(float)
    arr[..., :3] = arr[..., :3] * (1 - g[..., None]) + 255 * g[..., None]
    layer = Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    # soft drop shadow under the badge
    sh = Image.new("RGBA", (w, h), (0, 40, 50, 0))
    sm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(sm).ellipse([cx - 31, cy - 29, cx + 31, cy + 33], fill=90)
    sm = sm.filter(ImageFilter.GaussianBlur(3))
    img.paste(sh, (0, 0), sm)
    img.alpha_composite(layer)
    img.save(os.path.join(KIT, "info.png"))
    return
    img.paste(ink, (0, 0), mask)
    img.save(os.path.join(KIT, "info.png"))


if __name__ == "__main__":
    main()
