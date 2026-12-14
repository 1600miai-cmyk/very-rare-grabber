"""Chrome twin-tail hairstyle skin (default).

Y2K liquid teal chrome: a rounded hair cap with a centre part, long pointed bangs, two long
straight twin tails with fine pointed tips falling from tall black-and-pink chrome ties, and a
teal dot-matrix screen behind the bangs that holds the controls. Original, featureless design
drawn in code.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform

from .skin import SkinCanvas, SkinnedWindow, paint_chrome3d, paint_lcd

W, H = 860, 1090
CX = W / 2

TEAL_CHROME = ((0, "#eafffd"), (0.1, "#a9f1ea"), (0.24, "#1f8f8a"), (0.32, "#0b4d4f"), (0.42, "#5fd4cb"),
               (0.5, "#d9fffb"), (0.6, "#3bbcb3"), (0.72, "#0a4446"), (0.85, "#36aaa2"), (1, "#c6f7f2"))
SILVER = ((0, "#ffffff"), (0.12, "#d9dce2"), (0.3, "#6d7179"), (0.42, "#f4f6f8"), (0.55, "#9aa0a8"),
          (0.7, "#2b2e33"), (0.85, "#c9cdd3"), (1, "#7d8188"))
ONYX = ((0, "#9a9aa8"), (0.15, "#3a3a46"), (0.5, "#15151c"), (0.8, "#2c2c36"), (1, "#707080"))

WIG_PAL = dict(ink="#9ff7ee", dim="#4fbdb4", pink="#ff8fd0", lcd="#062024",
               ink_rgb="159, 247, 238", pink_rgb="255, 143, 208", field="rgba(2, 20, 22, 120)",
               disabled="#2f6e6a", disabled_border="#245553")
PINK = QColor("#ff4fae")


def mirror(path: QPainterPath) -> QPainterPath:
    return QTransform(-1, 0, 0, 1, W, 0).map(path)


# --------------------------------------------------------------------------- #
# Shapes
# --------------------------------------------------------------------------- #

BANG_EDGE = [  # bottom edge of the fringe, right to left (x, y)
    (664, 486), (614, 330), (598, 424), (562, 300), (530, 386), (490, 254), (454, 334),
    (CX, 236),                                         # centre part opening
    (406, 334), (370, 254), (330, 386), (298, 300), (262, 424), (246, 330), (196, 486),
]


def hair_front() -> QPainterPath:
    """Rounded cap with a small centre-part dip and the long pointed bangs."""
    p = QPainterPath()
    p.moveTo(196, 486)
    p.cubicTo(150, 330, 168, 170, 262, 96)
    p.cubicTo(320, 52, 380, 38, 418, 42)
    p.quadTo(CX, 58, 442, 42)                         # centre part dip
    p.cubicTo(480, 38, 540, 52, 598, 96)
    p.cubicTo(692, 170, 710, 330, 664, 486)
    prev = BANG_EDGE[0]
    for pt in BANG_EDGE[1:]:
        mx, my = (prev[0] + pt[0]) / 2, (prev[1] + pt[1]) / 2
        p.quadTo(mx + (6 if pt[1] > prev[1] else -6), my - 22, *pt)
        prev = pt
    p.closeSubpath()
    return p


def bang_strands() -> list[QPainterPath]:
    out = []
    tips = [pt for pt in BANG_EDGE if pt[1] > 300]
    for (x, y) in tips:
        s = QPainterPath(QPointF(CX + (x - CX) * 0.15, 54))
        s.quadTo(QPointF(CX + (x - CX) * 0.75, 120), QPointF(x, y - 10))
        out.append(s)
    for (x0, x1) in ((300, 230), (560, 630), (360, 300), (500, 560)):
        s = QPainterPath(QPointF(CX + (x0 - CX) * 0.2, 56))
        s.quadTo(QPointF(x0, 140), QPointF(x1, 330))
        out.append(s)
    return out


def tail_path() -> QPainterPath:
    """Long straight twin tail ending in fine pointed tips (left side)."""
    p = QPainterPath()
    p.moveTo(176, 150)
    p.cubicTo(110, 220, 60, 420, 52, 640)
    p.cubicTo(46, 820, 40, 940, 28, 1050)              # tip 1
    p.lineTo(60, 990)
    p.lineTo(66, 1080)                                 # tip 2
    p.lineTo(88, 1004)
    p.lineTo(108, 1066)                                # tip 3
    p.lineTo(118, 996)
    p.lineTo(150, 1040)                                # tip 4
    p.cubicTo(142, 900, 160, 700, 170, 560)
    p.cubicTo(178, 420, 196, 260, 214, 190)
    p.closeSubpath()
    return p


def tail_strands() -> list[QPainterPath]:
    out = []
    for k, (top, bot) in enumerate(((168, 40), (176, 62), (184, 84), (192, 104), (200, 126), (206, 142))):
        s = QPainterPath(QPointF(top, 170 + k * 6))
        s.cubicTo(QPointF(top - 70 + k * 4, 380), QPointF(bot + 14, 700), QPointF(bot, 1030))
        out.append(s)
    return out


def _tie_t(side: int) -> QTransform:
    t = QTransform()
    t.translate(CX + side * (CX - 178), 150)
    t.rotate(14 * side)
    return t


def tie_path(side: int) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(-24, -64, 48, 128), 6, 6)
    return _tie_t(side).map(p)


def tie_stripe(side: int) -> QPainterPath:
    p = QPainterPath()
    x = -24 if side < 0 else 14
    p.addRoundedRect(QRectF(x + 2, -58, 8, 116), 3, 3)
    return _tie_t(side).map(p)


def panel_path(i: float = 0.0) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(205 + i, 200 + i, 450 - 2 * i, 610 - 2 * i), 120 - i, 120 - i)
    return p


class WigCanvas(SkinCanvas):
    W, H = W, H

    def paint_device(self, p: QPainter):
        teal = dict(stops=TEAL_CHROME, outline="#042326")

        for tail, sign in ((tail_path(), 1), (mirror(tail_path()), -1)):
            paint_chrome3d(p, tail, angle=6 * sign, bevel=6, **teal)
            self.strands(p, tail, [s if sign > 0 else mirror(s) for s in tail_strands()])

        paint_chrome3d(p, panel_path(), stops=SILVER, outline="#111318", bevel=6, angle=0)
        paint_lcd(p, panel_path(14), QColor("#1e5d5c"), QColor("#051c20"))

        hair = hair_front()
        paint_chrome3d(p, hair, angle=4, bevel=8, **teal)
        self.strands(p, hair, bang_strands())
        self.streak(p, hair, (250, 170), (300, 90), (400, 62))
        self.streak(p, hair, (470, 62), (580, 96), (640, 220))

        for side in (-1, 1):
            paint_chrome3d(p, tie_path(side), stops=ONYX, outline="#050508", bevel=4)
            stripe = tie_stripe(side)
            glow = QColor(PINK)
            glow.setAlpha(100)
            p.strokePath(stripe, QPen(glow, 6))
            p.fillPath(stripe, PINK)
            p.strokePath(stripe, QPen(QColor("#ffd2ec"), 1))

    @staticmethod
    def strands(p: QPainter, clip: QPainterPath, curves):
        """Alternating dark grooves and bright glints, so the chrome reads as hair."""
        p.save()
        p.setClipPath(clip)
        for k, s in enumerate(curves):
            dark = QPen(QColor(3, 40, 42, 120), 1.8)
            dark.setCapStyle(Qt.RoundCap)
            p.strokePath(s, dark)
            if k % 2 == 0:
                lite = QPen(QColor(255, 255, 255, 150), 1.2)
                lite.setCapStyle(Qt.RoundCap)
                p.strokePath(s.translated(3, 0), lite)
        p.restore()

    @staticmethod
    def streak(p: QPainter, clip: QPainterPath, a, c, b):
        s = QPainterPath(QPointF(*a))
        s.quadTo(QPointF(*c), QPointF(*b))
        p.save()
        p.setClipPath(clip)
        for w, alpha in ((9, 60), (2.4, 235)):
            pen = QPen(QColor(255, 255, 255, alpha), w)
            pen.setCapStyle(Qt.RoundCap)
            p.strokePath(s, pen)
        p.restore()


class WigWindow(SkinnedWindow):
    CANVAS = WigCanvas
    PAL = WIG_PAL
    TITLE = "VERY RARE GRABBER"
    FOOTER_TAIL = ""
    LAYOUT = {
        "titlebar": (246, 440, 368, 24), "url": (236, 468, 388, 30), "format": (236, 504, 388, 30),
        "download": (300, 542, 260, 36), "save": (236, 588, 388, 28),
        "gif": (232, 622, 396, 28), "now": (240, 656, 380, 22), "bar": (250, 682, 360, 14),
        "buttons": (270, 704, 320, 26), "uninstall": (345, 736, 170, 20),
    }
    GIF_HINT = False
    SCALE = 0.72
