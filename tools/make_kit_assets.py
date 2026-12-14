"""Turn 1600miai-cmyk's design kit (shell.svg + assets/) into the files the app ships.

    python tools/make_kit_assets.py /path/to/Miku-Claude-Kit

Writes media_downloader/kit/shell.png (transparent outside the head, blank screen,
title + "Save to:" baked in) and copies the button crops. Run once; outputs are committed.
"""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

BUTTONS = ["minimize", "close", "queue", "stats", "paste", "download", "browse",
           "cancel", "openFolder", "uninstall"]
BAKED = ["title", "saveLabel"]


def main(kit: str):
    import json
    QGuiApplication([])
    out = os.path.join(os.path.dirname(__file__), "..", "media_downloader", "kit")
    os.makedirs(out, exist_ok=True)
    layout = json.load(open(os.path.join(kit, "layout.json")))
    img = QImage(1254, 1254, QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    QSvgRenderer(os.path.join(kit, "shell.svg")).render(p, QRectF(0, 0, 1254, 1254))
    for name in BAKED:
        x, y, w, h = layout[name]
        p.drawImage(QRectF(x, y, w, h), QImage(os.path.join(kit, "assets", name + ".png")))
    p.end()
    # the raster's black backdrop leaks inside the rough clip path: clear near-black edge pixels
    clear_backdrop(img)
    img.save(os.path.join(out, "shell.png"))
    for name in BUTTONS + BAKED:   # BAKED ones are redrawn over the video preview
        crop = QImage(os.path.join(kit, "assets", name + ".png")).convertToFormat(
            QImage.Format_ARGB32)
        if name in ("uninstall", "title", "saveLabel"):
            text_alpha(crop)           # light text on black: black becomes see-through
        else:
            clear_backdrop(crop)       # the display's black around pills/round buttons
        crop.save(os.path.join(out, name + ".png"))
    shutil.copy(os.path.join(kit, "layout.json"), out)
    make_arrow(os.path.join(out, "arrow.png"))


def make_arrow(path: str):
    """The black dropdown chevron of the format/quality pills (skin.css draws it in CSS)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPolygonF
    a = QImage(52, 36, QImage.Format_ARGB32_Premultiplied)
    a.fill(0)
    p = QPainter(a)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("#06131a"))
    p.setBrush(QColor("#06131a"))
    p.drawPolygon(QPolygonF([QPointF(2, 3), QPointF(50, 3), QPointF(26, 34)]))
    p.end()
    a.save(path)


def text_alpha(img: QImage):
    for y in range(img.height()):
        for x in range(img.width()):
            c = QColor.fromRgba(img.pixel(x, y))
            a = max(c.red(), c.green(), c.blue())
            if a < 255:
                k = 255 / max(a, 1)
                img.setPixel(x, y, QColor(min(255, round(c.red() * k)), min(255, round(c.green() * k)),
                                          min(255, round(c.blue() * k)), a).rgba())


def clear_backdrop(img: QImage):
    """Flood-fill from the border through near-black pixels and make them transparent."""
    w, h = img.width(), img.height()
    seen = bytearray(w * h)
    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h or seen[y * w + x]:
            continue
        seen[y * w + x] = 1
        c = QColor.fromRgba(img.pixel(x, y))
        if c.alpha() > 0 and max(c.red(), c.green(), c.blue()) > 40:
            continue
        img.setPixel(x, y, 0)
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


if __name__ == "__main__":
    main(sys.argv[1])
