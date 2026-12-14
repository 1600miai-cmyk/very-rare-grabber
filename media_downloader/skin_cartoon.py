"""Cartoon twin-tail head skin (default).

Bold flat-cartoon style: thick black outlines, flat teal hair with one cel-shade tone and a
yellow highlight band, jagged zigzag twin tails and razor bangs, square black-and-red hair
ties, a headset earpiece, and a charcoal screen face with the controls. Original, featureless
head drawn in code.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform

from .skin import SkinCanvas, SkinnedWindow

W, H = 860, 1100
CX = W / 2

HAIR = QColor("#86c4bc")
HAIR_SHADE = QColor("#5fa49c")
HIGHLIGHT = QColor("#f2e38e")
BLACK = QColor("#141416")
TIE = QColor("#2b2b30")
RED = QColor("#d9344d")
RIM = QColor("#c9ced3")
SCREEN = QColor("#2e3337")

CARTOON_PAL = dict(ink="#a8ebe2", dim="#62aea6", pink="#ff6177", lcd="#2e3337",
                   ink_rgb="168, 235, 226", pink_rgb="255, 97, 119", field="rgba(0, 0, 0, 70)",
                   disabled="#56706d", disabled_border="#44514f")


def mirror(path: QPainterPath) -> QPainterPath:
    return QTransform(-1, 0, 0, 1, W, 0).map(path)


def poly(pts) -> QPainterPath:
    p = QPainterPath()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    p.closeSubpath()
    return p


def ink(p: QPainter, path: QPainterPath, fill: QColor, width: float = 5.0):
    """Flat fill with a thick black cartoon outline (sharp mitred corners)."""
    pen = QPen(BLACK, width * 2)
    pen.setJoinStyle(Qt.MiterJoin)
    pen.setMiterLimit(3.0)
    p.strokePath(path, pen)
    p.fillPath(path, fill)


def shade(p: QPainter, clip: QPainterPath, region: QPainterPath, color: QColor = HAIR_SHADE):
    p.save()
    p.setClipPath(clip)
    p.fillPath(region, color)
    p.restore()


# --------------------------------------------------------------------------- #
# Shapes (left side; mirror() makes the right)
# --------------------------------------------------------------------------- #

TAIL_START, TAIL_END = 380, 1088   # below the face the tails are stretched down to TAIL_END


def _long(pts):
    k = (TAIL_END - TAIL_START) / (782 - TAIL_START)
    return [(x, y if y <= TAIL_START else TAIL_START + (y - TAIL_START) * k) for x, y in pts]


def tail_path() -> QPainterPath:
    """Long twin tail with stepped zigzag cuts on both edges."""
    return poly(_long([
        (206, 196), (120, 206), (58, 270), (34, 380), (52, 392), (20, 500), (46, 508),
        (14, 640), (60, 612), (52, 700), (96, 682), (110, 782),          # tip
        (130, 700), (152, 712), (140, 600), (166, 610), (152, 490), (178, 498),
        (168, 380), (196, 388), (214, 270),
    ]))


def tail_shade() -> QPainterPath:
    return poly(_long([(150, 230), (214, 270), (196, 388), (168, 380), (178, 498), (152, 490),
                       (166, 610), (140, 600), (152, 712), (130, 700), (112, 600), (124, 440), (130, 300)]))


def hair_path() -> QPainterPath:
    """Hair dome with jagged side locks and razor-straight bangs."""
    return poly([
        (120, 560), (106, 420), (124, 300), (150, 226), (210, 140), (300, 84), (420, 62),
        (440, 18), (474, 60),                                         # spiky top strand
        (560, 76), (650, 136), (712, 228), (738, 300), (754, 420), (740, 560),   # right lock tip
        (712, 470), (690, 500), (676, 330),
        (642, 392), (618, 300), (582, 376), (548, 286), (506, 366), (470, 256),
        (430, 356), (392, 268), (350, 372), (318, 288), (276, 384), (248, 300), (212, 392),
        (184, 330), (170, 500), (148, 470),
    ])


def hair_shade() -> QPainterPath:
    return poly([(520, 70), (650, 136), (712, 228), (738, 300), (754, 420), (740, 560),
                 (712, 470), (690, 500), (676, 330), (642, 392), (640, 250), (600, 150)])


def highlight_band() -> QPainterPath:
    return poly([(150, 250), (196, 170), (290, 110), (410, 92), (382, 122), (290, 150), (214, 210)])


def _shield(i: float) -> QPainterPath:
    L, R, T = 165 + i, 695 - i, 170 + i
    return poly([(L + 40, T), (R - 40, T), (R, T + 60), (R, 600 - i * 0.4), (582 - i * 0.6, 722 - i),
                 (CX, 748 - i * 1.2), (278 + i * 0.6, 722 - i), (L, 600 - i * 0.4), (L, T + 60)])


def tie_path(side: int) -> QPainterPath:
    """Square bracket-style hair tie."""
    t = QTransform()
    t.translate(CX + side * 238, 150)
    t.rotate(-12 * side)
    return t.map(poly([(-40, -40), (40, -40), (40, 40), (-40, 40)]))


def tie_bracket(side: int) -> QPainterPath:
    t = QTransform()
    t.translate(CX + side * 238, 150)
    t.rotate(-12 * side)
    if side > 0:
        t.scale(-1, 1)
    return t.map(poly([(-26, -26), (26, -26), (26, -12), (-12, -12), (-12, 26), (-26, 26)]))


def earpiece() -> QPainterPath:
    return poly([(700, 300), (736, 292), (744, 360), (708, 368)])


class CartoonCanvas(SkinCanvas):
    W, H = W, H

    def paint_device(self, p: QPainter):
        for t, sh in ((tail_path(), tail_shade()), (mirror(tail_path()), mirror(tail_shade()))):
            ink(p, t, HAIR)
            shade(p, t, sh)

        ink(p, _shield(0), RIM, 5)
        screen = _shield(20)
        p.fillPath(screen, SCREEN)
        p.save()
        p.setClipPath(screen)
        dot = QColor(255, 255, 255, 14)
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        for y in range(170, 760, 6):
            for x in range(180, 690, 6):
                p.drawRect(x, y, 2, 2)
        p.restore()
        p.strokePath(screen, QPen(BLACK, 4))

        hair = hair_path()
        ink(p, hair, HAIR, 5)
        shade(p, hair, hair_shade())
        shade(p, hair, highlight_band(), HIGHLIGHT)
        # a few black strand cuts, cartoon style
        p.save()
        p.setClipPath(hair)
        pen = QPen(BLACK, 3)
        pen.setCapStyle(Qt.FlatCap)
        for a, b in (((300, 120), (276, 250)), ((430, 110), (436, 240)), ((560, 120), (596, 250))):
            line = QPainterPath(QPointF(*a))
            line.lineTo(QPointF(*b))
            p.strokePath(line, pen)
        p.restore()

        ink(p, earpiece(), TIE, 4)
        p.fillPath(poly([(712, 312), (730, 308), (734, 348), (716, 352)]), RED)

        for side in (-1, 1):
            ink(p, tie_path(side), TIE, 5)
            p.fillPath(tie_bracket(side), RED)
            p.strokePath(tie_bracket(side), QPen(BLACK, 2))


class CartoonWindow(SkinnedWindow):
    CANVAS = CartoonCanvas
    PAL = CARTOON_PAL
    TITLE = "VERY RARE GRABBER"
    FOOTER_TAIL = ""
    LAYOUT = {
        "titlebar": (236, 400, 388, 24), "url": (215, 428, 430, 30), "format": (215, 464, 430, 30),
        "download": (300, 502, 260, 36), "save": (215, 548, 430, 28),
        "gif": (211, 582, 438, 28), "now": (221, 616, 418, 22), "bar": (231, 642, 398, 14),
        "buttons": (270, 662, 320, 26), "uninstall": (345, 694, 170, 20),
    }
    GIF_HINT = False
    SCALE = 0.8
