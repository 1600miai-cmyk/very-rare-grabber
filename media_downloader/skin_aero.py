"""Frutiger Aero twin-tail head skin (default).

Glossy aqua glass in a teal / pink / silver idol palette: a round hair dome with M-shaped
bangs, two hanging twin tails with floating bubbles, glossy hair-tie blocks, a headset mic,
and a bright frosted-glass face that holds the controls. Original design drawn in code
(no facial features, no copied artwork).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QTransform)

from .skin import SkinCanvas, SkinnedWindow

W, H = 700, 758
CX = W / 2

TEAL = "#39c5bb"
TEAL_DEEP = "#137f7a"
TEAL_LINE = "#0d5e5d"
PINK = "#e8418f"
INK = "#0b4f52"

AQUA_GLASS = ((0, "#d8fffb"), (0.18, "#9cece5"), (0.45, "#4fd0c6"), (0.75, "#25aaa1"), (1, "#127a76"))
GREY_GLASS = ((0, "#9aa3ad"), (0.45, "#4b525b"), (0.55, "#2c3138"), (1, "#5d6670"))
PINK_GLASS = ((0, "#ffd3ea"), (0.45, "#ff8cc6"), (0.55, "#ea4c98"), (1, "#ff9dd0"))
FACE_GLASS = ((0, "#ffffff"), (0.5, "#f1fdfc"), (1, "#d9f6f3"))

AERO_PAL = dict(ink=INK, dim="#3f8f8b", pink=PINK, lcd="#ffffff", ink_rgb="11, 79, 82",
                pink_rgb="232, 65, 143", field="#ffffff", disabled="#9bbfbd", disabled_border="#c3e3e0")


def mirror(path: QPainterPath) -> QPainterPath:
    return QTransform(-1, 0, 0, 1, W, 0).map(path)


# --------------------------------------------------------------------------- #
# Glossy glass material
# --------------------------------------------------------------------------- #

def paint_glass(p: QPainter, path: QPainterPath, stops=AQUA_GLASS, line=TEAL_LINE,
                gloss=0.46, shadow=True, angle_deg=0.0):
    r = path.boundingRect()
    if shadow:
        p.save()
        for k, a in ((8, 28), (5, 36), (3, 44)):
            p.translate(0, k * 0.4)
            p.fillPath(path, QColor(8, 60, 64, a))
        p.restore()
    if angle_deg:
        g = QLinearGradient(r.topLeft(), r.bottomRight())
    else:
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
    for pos, c in stops:
        g.setColorAt(pos, QColor(c))
    p.fillPath(path, g)
    p.save()
    p.setClipPath(path)
    # soft inner glow from the lower edge (light passing through the glass)
    glow = QRadialGradient(QPointF(r.center().x(), r.bottom()), max(r.width(), r.height()) * 0.6)
    glow.setColorAt(0, QColor(220, 255, 250, 120))
    glow.setColorAt(1, QColor(220, 255, 250, 0))
    p.fillRect(r, glow)
    # the signature Aero gloss: a bright lens over the top of the shape
    gl = QPainterPath()
    gl.addEllipse(QRectF(r.left() - r.width() * 0.08, r.top() - r.height() * 0.38,
                         r.width() * 1.16, r.height() * (0.38 + gloss)))
    gg = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * gloss))
    gg.setColorAt(0, QColor(255, 255, 255, 235))
    gg.setColorAt(0.55, QColor(255, 255, 255, 110))
    gg.setColorAt(1, QColor(255, 255, 255, 25))
    p.fillPath(gl, gg)
    # inner white rim
    p.translate(0, 1.5)
    p.strokePath(path, QPen(QColor(255, 255, 255, 200), 2.4))
    p.restore()
    p.strokePath(path, QPen(QColor(line), 1.6))


def paint_bubble(p: QPainter, cx, cy, r):
    g = QRadialGradient(QPointF(cx - r * 0.3, cy - r * 0.35), r * 1.2)
    g.setColorAt(0, QColor(255, 255, 255, 150))
    g.setColorAt(0.5, QColor(220, 255, 252, 40))
    g.setColorAt(0.85, QColor(200, 250, 245, 60))
    g.setColorAt(1, QColor(255, 255, 255, 170))
    p.setPen(QPen(QColor(255, 255, 255, 190), 1.2))
    p.setBrush(g)
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 230))
    p.drawEllipse(QPointF(cx - r * 0.38, cy - r * 0.42), r * 0.26, r * 0.16)


# --------------------------------------------------------------------------- #
# Shapes
# --------------------------------------------------------------------------- #

def face_path(i: float = 0.0) -> QPainterPath:
    """Face plate: M-shaped top edge (two peaks into the hair), straight sides, soft chin."""
    L, R = 140 + i, 560 - i
    B = 708 - i
    r = 92 - i
    peak_y = 236 + i
    notch_y = 344 + i * 1.3
    p = QPainterPath()
    p.moveTo(L, 440)
    p.cubicTo(L, 330, 226, 252 + i, 272, peak_y)
    p.cubicTo(298, 262 + i, 328, 300 + i, CX, notch_y)
    p.cubicTo(372, 300 + i, 402, 262 + i, 428, peak_y)
    p.cubicTo(474, 252 + i, R, 330, R, 440)
    p.lineTo(R, B - r)
    p.cubicTo(R, B - r * 0.45, R - r * 0.45, B, R - r, B)
    p.lineTo(L + r, B)
    p.cubicTo(L + r * 0.45, B, L, B - r * 0.45, L, B - r)
    p.closeSubpath()
    return p


def hair_path() -> QPainterPath:
    dome = QPainterPath()
    dome.addEllipse(QPointF(CX, 330), 268, 270)
    sides = QPainterPath()
    sides.addRoundedRect(QRectF(CX - 250, 300, 500, 340), 80, 80)
    return dome.united(sides).simplified()


TAIL_SQUASH = QTransform().translate(0, 150).scale(1, (738 - 150) / (912 - 150)).translate(0, -150)


def tail_path() -> QPainterPath:
    p = QPainterPath()
    p.moveTo(170, 150)
    p.cubicTo(70, 190, 14, 360, 16, 560)
    p.cubicTo(18, 740, 46, 858, 112, 900)
    p.cubicTo(140, 918, 166, 912, 176, 896)
    p.cubicTo(150, 892, 132, 864, 128, 820)
    p.cubicTo(120, 700, 120, 520, 150, 380)
    p.closeSubpath()
    return TAIL_SQUASH.map(p)


def hair_lines() -> list[QPainterPath]:
    out = []
    for (x0, y0, x1, y1, bend) in ((CX, 80, CX, 330, 0), (300, 90, 272, 236, -16),
                                   (400, 90, 428, 236, 16), (232, 120, 168, 380, -26),
                                   (468, 120, 532, 380, 26)):
        s = QPainterPath()
        s.moveTo(x0, y0)
        s.quadTo((x0 + x1) / 2 + bend, (y0 + y1) / 2, x1, y1)
        out.append(s)
    return out


def _tie_transform(side: int) -> QTransform:
    t = QTransform()
    t.translate(CX + side * 172, 96)
    t.rotate(24 * side)
    return t


def tie_path(side: int) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(-26, -34, 52, 68), 12, 12)
    return _tie_transform(side).map(p)


def tie_light(side: int) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(-17, -7, 34, 14), 7, 7)
    return _tie_transform(side).map(p)


def headset_wire() -> QPainterPath:
    s = QPainterPath()
    s.moveTo(146, 560)
    s.cubicTo(126, 636, 150, 718, 214, 730)
    return s


def headset_mic() -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(204, 718, 44, 22), 11, 11)
    return p


BUBBLES_LEFT = ((60, 420, 11), (84, 500, 7), (52, 560, 15), (92, 610, 6), (70, 668, 9))


class AeroCanvas(SkinCanvas):
    W, H = W, H

    def paint_device(self, p: QPainter):
        for path in (tail_path(), mirror(tail_path())):
            paint_glass(p, path, gloss=0.3)
        for (x, y, r) in BUBBLES_LEFT:
            paint_bubble(p, x, y, r)
            paint_bubble(p, W - x, y - 20, r * 0.9)

        hair = hair_path()
        paint_glass(p, hair, gloss=0.42)
        p.save()
        p.setClipPath(hair)
        pen = QPen(QColor(13, 94, 93, 70), 2)
        pen.setCapStyle(Qt.RoundCap)
        for s in hair_lines():
            p.strokePath(s, pen)
        p.restore()

        # face: frosted white glass with a teal rim
        face = face_path()
        paint_glass(p, face, stops=((0, "#bfeee9"), (1, "#7fd6cf")), gloss=0.0)
        inner = face_path(9)
        g = QLinearGradient(inner.boundingRect().topLeft(), inner.boundingRect().bottomLeft())
        for pos, c in FACE_GLASS:
            g.setColorAt(pos, QColor(c))
        p.fillPath(inner, g)
        p.save()
        p.setClipPath(inner)
        lens = QPainterPath()
        br = inner.boundingRect()
        lens.addEllipse(QRectF(br.left() - 60, br.top() - 140, br.width() + 120, 330))
        p.fillPath(lens, QColor(255, 255, 255, 120))
        shade = QLinearGradient(QPointF(0, br.bottom() - 80), QPointF(0, br.bottom()))
        shade.setColorAt(0, QColor(57, 197, 187, 0))
        shade.setColorAt(1, QColor(57, 197, 187, 45))
        p.fillRect(br, shade)
        p.restore()
        p.strokePath(inner, QPen(QColor(TEAL), 1.4))

        # hair ties: dark glass with a glossy pink light
        for side in (-1, 1):
            paint_glass(p, tie_path(side), stops=GREY_GLASS, line="#1d2126", gloss=0.5)
            paint_glass(p, tie_light(side), stops=PINK_GLASS, line="#b32a6c", gloss=0.5, shadow=False)

        # headset
        wire = headset_wire()
        for w, c in ((7, "#1d2126"), (4.5, "#aab3bd"), (1.4, "#ffffff")):
            pen = QPen(QColor(c), w)
            pen.setCapStyle(Qt.RoundCap)
            p.strokePath(wire, pen)
        paint_glass(p, headset_mic(), stops=GREY_GLASS, line="#1d2126", gloss=0.5, shadow=False)
        light = QPainterPath()
        light.addRoundedRect(QRectF(214, 725, 24, 6), 3, 3)
        paint_glass(p, light, stops=PINK_GLASS, line="#b32a6c", gloss=0.5, shadow=False)


def aero_css(body: str, title: str) -> str:
    btn = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:0.49 #e6fbf8, "
           "stop:0.5 #c2efea, stop:1 #ecfcfa)")
    btn_hover = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:0.49 #d4f7f3, "
                 "stop:0.5 #9fe6df, stop:1 #dcf9f6)")
    big = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #b5f4ee, stop:0.49 #55d3c9, "
           "stop:0.5 #23b2a7, stop:1 #62e0d6)")
    big_hover = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #c9f8f3, stop:0.49 #6fdcd3, "
                 "stop:0.5 #2fc2b7, stop:1 #7ae9e0)")
    pink = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffd9ed, stop:0.49 #ffa1d1, "
            "stop:0.5 #f0619f, stop:1 #ffa9d6)")
    field = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #ecfbf9)"
    return f"""
    * {{ font-family: "Segoe UI", "Helvetica Neue", "Arial", sans-serif; font-size: 14px; color: {INK}; }}
    QWidget#skinRoot, QWidget#pane, QMainWindow {{ background: transparent; border: none; }}
    QLabel {{ background: transparent; }}
    QLabel#title {{ font-size: 13px; font-weight: 700; letter-spacing: 3px; color: {TEAL_DEEP}; }}
    QLabel#dim {{ color: #3f8f8b; }}
    QLineEdit, QComboBox, QDoubleSpinBox {{ background: {field}; border: 1px solid #8fd8d1;
        border-radius: 10px; padding: 1px 10px; selection-background-color: {TEAL}; selection-color: white; }}
    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {TEAL}; }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox::down-arrow {{ image: none; width: 0; height: 0; border-left: 5px solid transparent;
        border-right: 5px solid transparent; border-top: 6px solid {TEAL_DEEP}; margin-right: 8px; }}
    QComboBox QAbstractItemView {{ background: white; border: 1px solid {TEAL};
        selection-background-color: {TEAL}; selection-color: white; outline: none; }}
    QPushButton {{ background: {btn}; border: 1px solid #6fcdc5; border-radius: 9px; padding: 1px 14px; }}
    QPushButton:hover {{ background: {btn_hover}; border-color: {TEAL}; }}
    QPushButton:pressed {{ background: #9fe6df; }}
    QPushButton:disabled {{ color: #9bbfbd; border-color: #c3e3e0; background: #f4fcfb; }}
    QPushButton#big {{ background: {big}; color: white; font-size: 15px; font-weight: 700;
        letter-spacing: 2px; border: 1px solid #12867f; border-radius: 13px; }}
    QPushButton#big:hover {{ background: {big_hover}; }}
    QPushButton#danger {{ background: {pink}; color: white; font-weight: 600; font-size: 12px;
        border: 1px solid #c93a7f; border-radius: 9px; padding: 0 12px; }}
    QPushButton#danger:hover {{ border-color: #a0215f; }}
    QPushButton#tiny {{ font-size: 11px; font-weight: 700; padding: 0; border-radius: 9px;
        min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; }}
    QCheckBox {{ background: transparent; }}
    QProgressBar {{ background: white; border: 1px solid #8fd8d1; border-radius: 7px; }}
    QProgressBar::chunk {{ border-radius: 6px; background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #c4f8f2, stop:0.5 #39c5bb, stop:1 #24a59c); }}
    QToolTip {{ background: white; color: {INK}; border: 1px solid {TEAL}; }}
    QMessageBox {{ background: #f2fdfc; }}
    QMessageBox QPushButton {{ min-width: 70px; }}
    """


class AeroWindow(SkinnedWindow):
    CANVAS = AeroCanvas
    PAL = AERO_PAL
    TITLE = "VERY RARE GRABBER"
    FOOTER_TAIL = ""
    LAYOUT = {
        "titlebar": (196, 368, 308, 22), "url": (170, 396, 360, 30), "format": (170, 432, 360, 30),
        "download": (225, 470, 250, 34), "save": (170, 512, 360, 28),
        "gif": (166, 546, 368, 28), "now": (176, 580, 348, 22), "bar": (186, 606, 328, 14),
        "buttons": (190, 628, 320, 26), "uninstall": (270, 660, 160, 20),
    }
    GIF_HINT = False
    SCALE = 0.8

    def make_css(self, body: str, title: str) -> str:
        return aero_css(body, title)
