"""Chrome twin-tail head skin (default).

An original, liquid-chrome silhouette: a thick crown band, a hooked fringe and spiky side
bangs, two twin tails sweeping round in big arcs to blade tips, outlined chevron hair ties
and a few 3D chrome sparkles. The face is a black glass screen that holds the controls.
Everything is drawn in code from chrome shapes.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QTransform

from .skin import SkinCanvas, SkinnedWindow, paint_chrome, paint_lcd, star_poly

W, H = 760, 804
CX = W / 2

# high-contrast liquid chrome: hard dark/bright bands like polished metal
CHROME = ((0, "#ffffff"), (0.06, "#eef0f3"), (0.15, "#9a9ea5"), (0.22, "#25272b"), (0.28, "#4c5056"),
          (0.37, "#f2f4f6"), (0.45, "#ffffff"), (0.53, "#b4b8be"), (0.6, "#35383d"), (0.67, "#0b0c0e"),
          (0.75, "#5f636a"), (0.86, "#e9ebee"), (0.93, "#ffffff"), (1, "#7d8188"))
CHROME_EDGE = QColor(0, 0, 0, 150)
CHROME_LINE = "#07080a"
CHROME_KW = dict(stops=CHROME, edge=CHROME_EDGE, outline=CHROME_LINE, rim_light=235, rim_width=2.2)

# silver text on black glass, pink only for the uninstall button
IDOL_PAL = dict(ink="#e4ebf2", dim="#8c98a5", pink="#ff8fd0", lcd="#050608",
                ink_rgb="228, 235, 242", pink_rgb="255, 143, 208", field="rgba(255, 255, 255, 14)",
                disabled="#4a525b", disabled_border="#353b42")


def mirror(path: QPainterPath) -> QPainterPath:
    return QTransform(-1, 0, 0, 1, W, 0).map(path)


def _band(path: QPainterPath, width: float) -> QPainterPath:
    st = QPainterPathStroker()
    st.setWidth(width)
    st.setJoinStyle(Qt.MiterJoin)
    st.setCapStyle(Qt.FlatCap)
    return st.createStroke(path).simplified()


# --------------------------------------------------------------------------- #
# Shapes (left side; mirror() makes the right)
# --------------------------------------------------------------------------- #

def crown_path() -> QPainterPath:
    """Thick chrome band arching over the head."""
    outer = QPainterPath()
    outer.addEllipse(QPointF(CX, 360), 280, 320)
    inner = QPainterPath()
    inner.addEllipse(QPointF(CX, 384), 205, 246)
    top = QPainterPath()
    top.addRect(QRectF(0, 0, W, 330))
    return outer.subtracted(inner).intersected(top).simplified()


def hook_bang() -> QPainterPath:
    """The big hooked lock that sweeps from the crown across the forehead."""
    p = QPainterPath()
    p.moveTo(232, 176)
    p.cubicTo(330, 136, 444, 196, 478, 300)          # sharp tip, lower right
    p.cubicTo(430, 236, 352, 206, 282, 222)
    p.closeSubpath()
    return p


def side_bangs() -> QPainterPath:
    """Left cluster of blade-like bangs hanging along the face edge."""
    p = QPainterPath()
    p.moveTo(150, 246)
    p.quadTo(150, 380, 178, 476)                      # long outer blade
    p.quadTo(186, 380, 206, 322)
    p.quadTo(206, 352, 222, 372)                      # middle blade
    p.quadTo(226, 330, 244, 296)
    p.quadTo(246, 316, 262, 328)                      # short inner blade
    p.quadTo(260, 288, 290, 252)
    p.lineTo(230, 214)
    p.closeSubpath()
    return p


def tail_path() -> QPainterPath:
    """Left twin tail: a wide arc from the crown down to a blade tip, with a cut slot."""
    p = QPainterPath()
    p.moveTo(160, 236)
    p.cubicTo(64, 292, 24, 430, 30, 544)
    p.cubicTo(36, 664, 118, 752, 240, 798)            # main blade tip
    p.cubicTo(196, 770, 172, 752, 160, 732)
    p.quadTo(176, 760, 178, 790)                      # secondary barb
    p.cubicTo(122, 742, 98, 690, 96, 640)
    p.cubicTo(92, 540, 104, 420, 178, 300)
    p.closeSubpath()
    slot = QPainterPath()
    slot.moveTo(66, 430)
    slot.quadTo(44, 570, 118, 694)
    slot.quadTo(68, 572, 82, 430)
    slot.closeSubpath()
    return p.subtracted(slot).simplified()


def tie_path() -> QPainterPath:
    """Outlined chevron + triangle hair tie, built as chrome bands."""
    chev = QPainterPath()
    chev.moveTo(124, 234)
    chev.lineTo(202, 92)
    chev.lineTo(262, 92)
    chev.lineTo(302, 160)
    tri = QPainterPath()
    tri.moveTo(238, 178)
    tri.lineTo(268, 124)
    tri.lineTo(300, 178)
    tri.closeSubpath()
    return _band(chev, 15).united(_band(tri, 12)).simplified()


def face_path(i: float = 0.0) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(160 + i, 180 + i, 440 - 2 * i, 524 - 2 * i), 150 - i, 150 - i)
    return p


def sparkle(cx, cy, r) -> QPainterPath:
    p = QPainterPath()
    p.addPolygon(star_poly(cx, cy, r, r * 0.22, 4))
    p.closeSubpath()
    return p


SPARKLES = ((54, 252, 36), (708, 212, 30), (728, 272, 16))


class IdolCanvas(SkinCanvas):
    W, H = W, H

    def paint_device(self, p: QPainter):
        # black glass face (behind the hair) with a thin chrome rim
        paint_lcd(p, face_path(4), QColor("#12181c"), QColor("#020304"))
        paint_chrome(p, _band(face_path(4), 7), shadow=False, **CHROME_KW)

        # crown + both tails as one seamless piece of chrome
        hair = crown_path().united(tail_path()).united(mirror(tail_path())).simplified()
        paint_chrome(p, hair, angle=0, **CHROME_KW)
        self.paint_streaks(p, [((48, 470), (40, 600), (110, 720)), ((W - 48, 470), (W - 40, 600), (W - 110, 720)),
                               ((230, 110), (330, 52), (470, 70)), ((560, 120), (610, 170), (636, 250)),
                               ((112, 300), (80, 360), (62, 430))], clip=hair)

        for path in (side_bangs(), mirror(side_bangs())):
            paint_chrome(p, path, angle=10, **CHROME_KW)
        hook = hook_bang()
        paint_chrome(p, hook, angle=30, **CHROME_KW)
        self.paint_streaks(p, [((262, 176), (360, 160), (440, 236))], clip=hook)

        for path in (tie_path(), mirror(tie_path())):
            paint_chrome(p, path, angle=20, **CHROME_KW)

        for (x, y, r) in SPARKLES:
            paint_chrome(p, sparkle(x, y, r), angle=35, **CHROME_KW)

    @staticmethod
    def paint_streaks(p: QPainter, curves, clip: QPainterPath):
        """Sharp white reflection streaks, the signature of polished chrome."""
        p.save()
        p.setClipPath(clip)
        for a, c, b in curves:
            s = QPainterPath()
            s.moveTo(*a)
            s.quadTo(QPointF(*c), QPointF(*b))
            glow = QPen(QColor(255, 255, 255, 70), 8)
            glow.setCapStyle(Qt.RoundCap)
            p.strokePath(s, glow)
            core = QPen(QColor(255, 255, 255, 235), 2.2)
            core.setCapStyle(Qt.RoundCap)
            p.strokePath(s, core)
        p.restore()


class IdolWindow(SkinnedWindow):
    CANVAS = IdolCanvas
    PAL = IDOL_PAL
    TITLE = "VERY RARE GRABBER"
    FOOTER_TAIL = ""
    LAYOUT = {
        "titlebar": (250, 336, 290, 22), "url": (212, 366, 336, 30), "format": (212, 402, 336, 30),
        "download": (270, 440, 220, 34), "save": (200, 484, 360, 28),
        "gif": (196, 518, 368, 28), "now": (206, 554, 348, 22), "bar": (216, 580, 328, 14),
        "buttons": (210, 602, 340, 26), "uninstall": (300, 636, 160, 20),
    }
    GIF_HINT = False
    SCALE = 0.75
