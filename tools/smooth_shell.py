"""Second pass on kit/shell.png: restore the hair ties that the backdrop flood cut into,
fill them solid, and give the whole silhouette a smooth anti-aliased edge.

    python tools/smooth_shell.py /path/to/Miku-Claude-Kit   (needs numpy + scipy)
"""
import base64
import os
import re
import sys

import numpy as np
from scipy import ndimage

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "media_downloader", "kit", "shell.png")


def to_np(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format_RGBA8888)
    a = np.frombuffer(img.constBits(), np.uint8, img.sizeInBytes())
    return a.reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width()].copy()


def main(kit: str):
    QGuiApplication([])
    svg = open(os.path.join(kit, "shell.svg")).read()
    raw = QImage.fromData(base64.b64decode(re.search(r'base64,([^"]+)"', svg)[1]))
    raw = to_np(raw)
    cur = to_np(QImage(OUT))
    # background = near-black pixels connected to the border (same rule as make_kit_assets)
    dark = raw[..., :3].max(axis=2) <= 40
    lab, _ = ndimage.label(dark)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, border[border > 0])
    fg = ~bg
    # bridge the ties' dark stripes and fill every hole: the head becomes one solid shape
    disk = lambda r: (np.add.outer(np.arange(-r, r + 1) ** 2, np.arange(-r, r + 1) ** 2) <= r * r)  # noqa: E731
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(fg, disk(14), border_value=0))
    solid = ndimage.binary_opening(solid, disk(3))            # drop stray specks
    solid = ndimage.binary_erosion(solid, disk(3))            # cut the stair-stepped dark outline
    alpha = ndimage.gaussian_filter(solid.astype(np.float32), 1.3)
    alpha = np.clip((alpha - 0.5) * 1.6 + 0.5, 0, 1)          # soft but not blurry
    rgb = np.where(cur[..., 3:4] > 200, cur[..., :3], raw[..., :3])
    out = np.dstack([rgb, (alpha * 255).round().astype(np.uint8)])
    img = QImage(out.tobytes(), out.shape[1], out.shape[0], out.shape[1] * 4, QImage.Format_RGBA8888)
    img.convertToFormat(QImage.Format_ARGB32).save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
