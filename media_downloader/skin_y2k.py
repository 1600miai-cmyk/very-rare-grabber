"""Y2K twin-tail head skin (default): the first design 1600miai-cmyk picked.

A chibi head with teal chrome twin tails, spiky bangs and a stray top strand, pink-lit hair
ties, a pearl chrome rim and a teal dot-matrix LCD face with pixel text. Original design
drawn entirely in code (no facial features, no copied artwork). Uses today's compact
interface (status line instead of a download list).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform

from .skin import SkinCanvas, SkinnedWindow, paint_chrome3d, paint_lcd

W, H = 860, 780
CX = W / 2

TEAL = ((0, "#e6fffc"), (0.12, "#9eeee6"), (0.36, "#2aa69e"), (0.5, "#74dcd3"),
        (0.62, "#39c5bb"), (0.84, "#0d5c5e"), (1, "#7fe0d8"))
PEARL = ((0, "#ffffff"), (0.15, "#f3eef6"), (0.4, "#c9c3d6"), (0.5, "#f4f0fa"),
         (0.7, "#d8d2e4"), (0.88, "#a59fb8"), (1, "#ece8f3"))
ONYX = ((0, "#9a9aa8"), (0.15, "#3a3a46"), (0.5, "#15151c"), (0.8, "#2c2c36"), (1, "#707080"))

Y2K_PAL = dict(ink="#9ff7ee", dim="#4fbdb4", pink="#ff8fd0", lcd="#062024",
               ink_rgb="159, 247, 238", pink_rgb="255, 143, 208", field="rgba(2, 20, 22, 120)",
               disabled="#2f6e6a", disabled_border="#245553")
PINK = QColor(Y2K_PAL["pink"])
HAIR_LINE = QColor(8, 70, 72, 150)

# the tails were designed for a taller head; squash them to the compact height
TAIL_SQUASH = QTransform().translate(0, 150).scale(1, (770 - 150) / (952 - 150)).translate(0, -150)


def _round_pen(width: float) -> QPen:
    pen = QPen(HAIR_LINE, width)
    pen.setCapStyle(Qt.RoundCap)
    return pen


def mirror(path: QPainterPath) -> QPainterPath:
    return QTransform(-1, 0, 0, 1, W, 0).map(path)


def _shield(i: float) -> QPainterPath:
    """Angular shield face: straight sides, chamfered jaw, pointed chin."""
    L, R, T = 165 + i, 695 - i, 170 + i
    p = QPainterPath()
    p.moveTo(L + 40, T)
    p.lineTo(R - 40, T)
    p.lineTo(R, T + 60)
    p.lineTo(R, 600 - i * 0.4)
    p.lineTo(582 - i * 0.6, 722 - i)
    p.lineTo(CX, 748 - i * 1.2)
    p.lineTo(278 + i * 0.6, 722 - i)
    p.lineTo(L, 600 - i * 0.4)
    p.lineTo(L, T + 60)
    p.closeSubpath()
    return p


def face_path() -> QPainterPath:
    return _shield(0)


def lcd_path() -> QPainterPath:
    return _shield(22)


def tail_path() -> QPainterPath:
    """Bladed tribal tail: outward barb, inward hook, needle tip and a crescent cut-out."""
    p = QPainterPath()
    p.moveTo(186, 228)
    p.cubicTo(96, 214, 28, 330, 32, 480)
    p.cubicTo(30, 540, 16, 590, 2, 646)          # outward barb (sharp)
    p.cubicTo(30, 616, 48, 606, 58, 626)
    p.cubicTo(70, 744, 100, 864, 150, 956)       # needle tip
    p.cubicTo(128, 904, 120, 852, 122, 804)
    p.cubicTo(150, 792, 178, 770, 200, 726)      # inward hook (sharp)
    p.cubicTo(168, 744, 140, 732, 132, 700)
    p.cubicTo(118, 620, 128, 540, 172, 470)
    p.lineTo(214, 250)
    p.closeSubpath()
    a = QPainterPath()
    a.addEllipse(QRectF(62, 300, 76, 150))
    b = QPainterPath()
    b.addEllipse(QRectF(84, 286, 76, 150))
    crescent = a.subtracted(b)
    return TAIL_SQUASH.map(p.subtracted(crescent).simplified())


def tail_strands() -> list[QPainterPath]:
    out = []
    for (a, b, c, d) in (((150, 262), (70, 420), (60, 700), (128, 900)),
                         ((172, 300), (110, 480), (96, 700), (138, 920)),
                         ((120, 270), (50, 420), (54, 640), (90, 780))):
        s = QPainterPath()
        s.moveTo(*a)
        s.cubicTo(QPointF(*b), QPointF(*c), QPointF(*d))
        out.append(TAIL_SQUASH.map(s))
    return out


BANGS = [  # bottom edge of the fringe, right to left: (x, y)
    (676, 330), (630, 378), (604, 304), (560, 362), (522, 284), (474, 356),
    (436, 252), (398, 352), (356, 276), (318, 364), (280, 300), (236, 372), (190, 330),
]


def hair_path() -> QPainterPath:
    p = QPainterPath()
    p.moveTo(118, 540)                              # pointed side lock
    p.cubicTo(100, 210, 262, 64, 430, 64)
    p.cubicTo(598, 64, 760, 210, 742, 540)          # pointed side lock
    p.cubicTo(724, 490, 704, 462, 684, 452)
    prev = BANGS[0]
    p.lineTo(*prev)
    for pt in BANGS[1:]:
        mx, my = (prev[0] + pt[0]) / 2, (prev[1] + pt[1]) / 2
        p.quadTo(mx, my - 30, *pt)     # deep concave edges -> razor spikes
        prev = pt
    p.cubicTo(156, 462, 136, 490, 118, 540)
    p.closeSubpath()
    a = QPainterPath()  # the little stray strand on top
    a.moveTo(412, 70)
    a.cubicTo(380, 24, 440, 2, 506, 6)             # razor hook
    a.cubicTo(452, 16, 426, 36, 448, 68)
    a.closeSubpath()
    return p.united(a).simplified()


def hair_lines() -> list[QPainterPath]:
    out = []
    for (x0, y0, x1, y1, bend) in ((430, 80, 436, 250, 0), (380, 90, 356, 270, -18),
                                   (480, 90, 522, 280, 18), (320, 120, 280, 298, -20),
                                   (540, 120, 600, 300, 22), (260, 170, 236, 368, -10),
                                   (600, 170, 630, 370, 10)):
        s = QPainterPath()
        s.moveTo(x0, y0)
        s.quadTo((x0 + x1) / 2 + bend, (y0 + y1) / 2, x1, y1)
        out.append(s)
    return out


def _tie_transform(side: int) -> QTransform:
    t = QTransform()
    t.translate(CX + side * (CX - 186), 222)
    t.rotate(28 * side)
    return t


def _poly(pts) -> QPainterPath:
    p = QPainterPath()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    p.closeSubpath()
    return p


def tie_path(side: int) -> QPainterPath:
    """Faceted blade-shaped hair tie."""
    return _tie_transform(side).map(_poly([(0, -70), (26, -38), (22, 48), (0, 72), (-22, 48), (-26, -38)]))


def tie_led(side: int) -> QPainterPath:
    return _tie_transform(side).map(_poly([(0, -50), (7, 0), (0, 50), (-7, 0)]))


class Y2KCanvas(SkinCanvas):
    W, H = W, H

    def paint_device(self, p: QPainter):
        teal = dict(stops=TEAL, outline="#06262a")
        for path, ang in ((tail_path(), 18), (mirror(tail_path()), -18)):
            paint_chrome3d(p, path, angle=ang, bevel=7, **teal)
        p.setBrush(Qt.NoBrush)
        for s in tail_strands():
            for path, clip in ((s, tail_path()), (mirror(s), mirror(tail_path()))):
                p.save()
                p.setClipPath(clip)
                p.strokePath(path, _round_pen(1.8))
                p.restore()
        for clip, pts in ((tail_path(), ((60, 300), (34, 420), (44, 560))),
                          (mirror(tail_path()), ((W - 60, 300), (W - 34, 420), (W - 44, 560)))):
            self.streak(p, clip, *pts)

        paint_chrome3d(p, face_path(), stops=PEARL, outline="#2b2540", bevel=8, angle=0)
        paint_lcd(p, lcd_path(), QColor("#1e5d5c"), QColor("#051c20"))

        hair = hair_path()
        paint_chrome3d(p, hair, angle=6, bevel=9, **teal)
        p.save()
        p.setClipPath(hair)
        for s in hair_lines():
            p.strokePath(s, _round_pen(2.0))
        p.restore()
        self.streak(p, hair, (240, 160), (300, 96), (420, 78))
        self.streak(p, hair, (560, 120), (640, 170), (690, 300))
        self.streak(p, hair, (430, 60), (450, 28), (492, 10))

        for side in (-1, 1):
            paint_chrome3d(p, tie_path(side), stops=ONYX, outline="#050508", bevel=5, shadow=True)
            led = tie_led(side)
            glow = QColor(PINK)
            glow.setAlpha(90)
            p.strokePath(led, QPen(glow, 7))
            p.fillPath(led, QColor("#ff4fae"))
            p.strokePath(led, QPen(QColor("#ffd2ec"), 1.2))

    @staticmethod
    def streak(p: QPainter, clip: QPainterPath, a, c, b):
        """A crisp specular streak that follows the form."""
        s = QPainterPath()
        s.moveTo(*a)
        s.quadTo(QPointF(*c), QPointF(*b))
        p.save()
        p.setClipPath(clip)
        for w, alpha in ((9, 60), (2.4, 235)):
            pen = QPen(QColor(255, 255, 255, alpha), w)
            pen.setCapStyle(Qt.RoundCap)
            p.strokePath(s, pen)
        p.restore()


class Y2KWindow(SkinnedWindow):
    CANVAS = Y2KCanvas
    PAL = Y2K_PAL
    TITLE = "VERY RARE GRABBER"
    FOOTER_TAIL = ""
    LAYOUT = {
        "titlebar": (236, 382, 388, 24), "url": (215, 410, 430, 30), "format": (215, 446, 430, 30),
        "download": (300, 484, 260, 36), "save": (215, 530, 430, 28),
        "gif": (211, 564, 438, 28), "now": (221, 598, 418, 22), "bar": (231, 624, 398, 14),
        "buttons": (270, 646, 320, 26), "uninstall": (345, 678, 170, 20),
    }
    GIF_HINT = False
    SCALE = 0.8
