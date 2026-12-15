"""Y2K "chrome kitty" skin: a frameless, custom-shaped window with green LCD screens.

All art is drawn in code (no image assets), so it scales cleanly and stays original.
Run the plain UI instead with `python main.py --classic`.
"""
from __future__ import annotations

import math
import re
import os

from PySide6.QtCore import QPointF, QRectF, Qt, Slot
from PySide6.QtGui import (QBitmap, QBrush, QImage, QPainterPathStroker, QRegion, QColor, QFont, QFontDatabase, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QCheckBox, QProgressBar,
                               QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QTableWidget, QWidget)

from .core import BROWSERS, FORMATS, GIF_FPS, find_deno, find_ffmpeg
from .gui import COL_FORMAT, COL_PROGRESS, COL_STATUS, COL_TITLE, MainWindow

W, H = 760, 872

# LCD palette
INK = "#bcc8ff"        # lavender-blue pixel text
INK_DIM = "#8190d8"
PINK = "#f3a6e6"
GEM = QColor("#7dff9a")
LCD_HI = QColor("#41604d")
LCD_LO = QColor("#18261f")

KITTY_PAL = dict(ink=INK, dim=INK_DIM, pink=PINK, lcd="#18261f", ink_rgb="188, 200, 255",
                 pink_rgb="243, 166, 230", field="rgba(10, 22, 16, 110)", disabled="#52608f",
                 disabled_border="#3d4a6e")

FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")


def load_fonts() -> tuple[str, str]:
    """Returns (body font family, title font family); falls back to monospace."""
    fams = []
    for f in ("VT323-Regular.ttf", "Silkscreen-Regular.ttf"):
        fid = QFontDatabase.addApplicationFont(os.path.join(FONT_DIR, f))
        names = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        fams.append(names[0] if names else "Monospace")
    return fams[0], fams[1]


# --------------------------------------------------------------------------- #
# Shapes
# --------------------------------------------------------------------------- #

def head_path() -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(150, 44, 460, 228), 92, 92)
    for side in (-1, 1):
        cx = 380
        ear = QPainterPath()
        x = lambda v: cx + side * (v - cx)  # noqa: E731  mirror helper
        ear.moveTo(x(178), 118)
        ear.quadTo(x(150), 40, x(186), 8)
        ear.quadTo(x(206), -2, x(236), 26)
        ear.quadTo(x(262), 46, x(300), 52)
        ear.lineTo(x(300), 110)
        ear.closeSubpath()
        p = p.united(ear)
    return p.simplified()


def head_screen() -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(178, 72, 404, 176), 64, 64)
    return p


def neck_path() -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(QRectF(318, 250, 124, 70), 26, 26)
    return p


def body_path(inset: float = 0.0) -> QPainterPath:
    i = inset
    p = QPainterPath()
    p.moveTo(170 + i, 292 + i)
    p.lineTo(590 - i, 292 + i)
    p.cubicTo(662 - i, 292 + i, 690 - i, 332 + i, 690 - i, 404)
    p.lineTo(690 - i, 690)
    p.cubicTo(690 - i, 800 - i, 622 - i, 852 - i, 520, 852 - i)
    p.cubicTo(452, 852 - i, 422, 830 - i, 380, 826 - i)
    p.cubicTo(338, 830 - i, 308, 852 - i, 240, 852 - i)
    p.cubicTo(138 + i, 852 - i, 70 + i, 800 - i, 70 + i, 690)
    p.lineTo(70 + i, 404)
    p.cubicTo(70 + i, 332 + i, 98 + i, 292 + i, 170 + i, 292 + i)
    p.closeSubpath()
    return p


def wing_path(side: int) -> tuple[QPainterPath, list[QPainterPath]]:
    """Outer wing (behind the body) and its see-through cutouts."""
    def mx(v):
        return v if side < 0 else W - v
    outer = QPainterPath()
    outer.moveTo(mx(150), 214)
    outer.quadTo(mx(118), 150, mx(58), 124)            # upper spike
    outer.cubicTo(mx(78), 168, mx(4), 250, mx(10), 380)
    outer.cubicTo(mx(14), 520, mx(60), 600, mx(112), 640)
    outer.quadTo(mx(96), 690, mx(118), 742)            # lower curl
    outer.quadTo(mx(140), 690, mx(150), 660)
    outer.lineTo(mx(150), 214)
    outer.closeSubpath()
    holes = []
    for (x, y, w, h, rot) in ((52, 238, 62, 132, -18), (34, 392, 52, 98, 0), (64, 520, 46, 82, 22)):
        hp = QPainterPath()
        hp.addEllipse(QRectF(-w / 2, -h / 2, w, h))
        from PySide6.QtGui import QTransform
        t = QTransform()
        t.translate(mx(x + w / 2), y + h / 2)
        t.rotate(rot if side < 0 else -rot)
        holes.append(t.map(hp))
    return outer, holes


# --------------------------------------------------------------------------- #
# Materials
# --------------------------------------------------------------------------- #

SILVER = ((0, "#fbfbff"), (0.12, "#d6d5e2"), (0.38, "#8e8ca2"), (0.5, "#c3c2d2"),
          (0.62, "#a5a3b8"), (0.84, "#625f76"), (1, "#cfcede"))


def _grad_line(r: QRectF, angle: float | None):
    if angle is None:
        return r.topLeft(), r.bottomLeft()
    a = math.radians(angle)
    dx, dy = math.sin(a), math.cos(a)          # 0deg = top->bottom, 90deg = left->right
    half = (abs(dx) * r.width() + abs(dy) * r.height()) / 2
    c = r.center()
    return QPointF(c.x() - dx * half, c.y() - dy * half), QPointF(c.x() + dx * half, c.y() + dy * half)


def paint_chrome(p: QPainter, path: QPainterPath, shadow=True, stops=SILVER,
                 edge=QColor(40, 36, 60, 110), outline="#2b2838", angle: float | None = None,
                 rim_light=190, rim_width=4.0):
    r = path.boundingRect()
    if shadow:
        p.save()
        p.translate(0, 7)
        p.fillPath(path, QColor(0, 0, 0, 70))
        p.restore()
    g = QLinearGradient(*_grad_line(r, angle))
    for pos, c in stops:
        g.setColorAt(pos, QColor(c))
    p.fillPath(path, g)
    # side darkening for roundness
    gs = QLinearGradient(r.topLeft(), r.topRight())
    gs.setColorAt(0, edge)
    gs.setColorAt(0.18, QColor(0, 0, 0, 0))
    gs.setColorAt(0.82, QColor(0, 0, 0, 0))
    gs.setColorAt(1, edge)
    p.fillPath(path, gs)
    # inner rim light (top) and inner shade (bottom)
    p.save()
    p.setClipPath(path)
    p.translate(0, 3.5)
    p.strokePath(path, QPen(QColor(255, 255, 255, rim_light), rim_width))
    p.translate(0, -7)
    p.strokePath(path, QPen(QColor(30, 26, 48, 120), 5))
    p.restore()
    p.strokePath(path, QPen(QColor(outline), 1.6))


def paint_specular(p: QPainter, cx, cy, rx, ry, alpha=170):
    g = QRadialGradient(QPointF(cx, cy), max(rx, ry))
    g.setColorAt(0, QColor(255, 255, 255, alpha))
    g.setColorAt(1, QColor(255, 255, 255, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(cx, cy), rx, ry)


_dot_tile: QPixmap | None = None


def dot_tile() -> QPixmap:
    global _dot_tile
    if _dot_tile is None:
        t = QPixmap(3, 3)
        t.fill(Qt.transparent)
        q = QPainter(t)
        q.setPen(QColor(0, 0, 0, 70))
        q.drawLine(2, 0, 2, 2)
        q.drawLine(0, 2, 2, 2)
        q.end()
        _dot_tile = t
    return _dot_tile


def paint_lcd(p: QPainter, path: QPainterPath, hi: QColor = LCD_HI, lo: QColor = LCD_LO):
    r = path.boundingRect()
    # bezel
    p.strokePath(path, QPen(QColor("#1d1b28"), 7))
    p.strokePath(path, QPen(QColor("#6d6a84"), 2))
    g = QRadialGradient(r.center() - QPointF(0, r.height() * 0.15), max(r.width(), r.height()) * 0.7)
    g.setColorAt(0, hi)
    g.setColorAt(1, lo)
    p.fillPath(path, g)
    p.fillPath(path, QBrush(dot_tile()))
    p.save()
    p.setClipPath(path)
    p.strokePath(path, QPen(QColor(0, 0, 0, 150), 16))          # inner shadow
    glare = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.45))
    glare.setColorAt(0, QColor(255, 255, 255, 42))
    glare.setColorAt(1, QColor(255, 255, 255, 0))
    gp = QPainterPath()
    gp.addEllipse(QRectF(r.left() - r.width() * 0.1, r.top() - r.height() * 0.55,
                         r.width() * 1.2, r.height() * 0.95))
    p.fillPath(gp, glare)
    p.restore()


# --------------------------------------------------------------------------- #
# Doodles
# --------------------------------------------------------------------------- #

def star_poly(cx, cy, r_out, r_in, points=5, rot=-90):
    pts = []
    for k in range(points * 2):
        r = r_out if k % 2 == 0 else r_in
        a = math.radians(rot + k * 180 / points)
        pts.append(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)))
    return QPolygonF(pts)


def heart_path(cx, cy, s) -> QPainterPath:
    h = QPainterPath()
    h.moveTo(cx, cy + s * 0.9)
    h.cubicTo(cx - s * 1.3, cy, cx - s * 0.9, cy - s * 1.0, cx, cy - s * 0.35)
    h.cubicTo(cx + s * 0.9, cy - s * 1.0, cx + s * 1.3, cy, cx, cy + s * 0.9)
    return h


def paint_doodles(p: QPainter):
    p.setBrush(Qt.NoBrush)
    lav = QPen(QColor(INK), 1.6)
    pink = QPen(QColor(PINK), 1.8)
    p.setPen(lav)
    p.drawPolygon(star_poly(222, 64, 10, 4.2, rot=-80))
    p.drawPolygon(star_poly(40, 712, 13, 5.5))
    p.drawPolygon(star_poly(718, 610, 9, 3.6, 4))
    p.drawPolygon(star_poly(560, 270, 7, 2.6, 4))
    p.setPen(pink)
    p.drawPath(heart_path(36, 760, 9))
    p.drawPath(heart_path(574, 236, 6))
    p.drawPath(heart_path(380, 846, 12))
    # swirl
    sw = QPainterPath()
    sw.moveTo(52, 806)
    for k in range(1, 40):
        a = k * 0.32
        rr = 1.2 * k ** 0.85
        sw.lineTo(52 + rr * math.cos(a), 806 + rr * math.sin(a))
    p.drawPath(sw)
    p.setPen(lav)
    # tiny dots
    for (x, y) in ((598, 92), (590, 102), (204, 236), (712, 646), (24, 690)):
        p.drawEllipse(QPointF(x, y), 1.5, 1.5)


def paint_gem(p: QPainter, cx, cy):
    ring = QPainterPath()
    ring.addEllipse(QPointF(cx, cy), 19, 19)
    paint_chrome(p, ring, shadow=False)
    inner = QRadialGradient(QPointF(cx - 3, cy - 4), 15)
    inner.setColorAt(0, QColor("#3d6b49"))
    inner.setColorAt(1, QColor("#10241a"))
    p.setPen(QPen(QColor("#1d1b28"), 1.5))
    p.setBrush(inner)
    p.drawEllipse(QPointF(cx, cy), 12.5, 12.5)
    glow = QRadialGradient(QPointF(cx, cy), 14)
    glow.setColorAt(0, QColor(125, 255, 154, 120))
    glow.setColorAt(1, QColor(125, 255, 154, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), 14, 14)
    p.setPen(QPen(GEM, 1.8))
    p.setBrush(QColor(125, 255, 154, 70))
    p.drawPath(heart_path(cx, cy + 0.5, 6.5))
    paint_specular(p, cx - 5, cy - 6, 5, 3, 200)


# An original little pixel mascot ("Kiki", a star-eared kitty), 1 = lit pixel, 2 = accent
MASCOT = [
    "..1..........1..",
    ".111........111.",
    ".1221......1221.",
    ".1..11111111..1.",
    "1..............1",
    "1...11....11...1",
    "1...11....11...1",
    "1..............1",
    "1.22...11...22.1",
    ".1.....11.....1.",
    "..11........11..",
    "....11111111....",
    "...1..1..1..1...",
    "...1.2.11.2.1...",
    "....11....11....",
]


def paint_mascot(p: QPainter, cx, cy, px=9, alpha=80):
    rows = len(MASCOT)
    cols = len(MASCOT[0])
    x0 = cx - cols * px / 2
    y0 = cy - rows * px / 2
    p.setPen(Qt.NoPen)
    for r, line in enumerate(MASCOT):
        for c, ch in enumerate(line):
            if ch == ".":
                continue
            col = QColor(INK) if ch == "1" else QColor(PINK)
            col.setAlpha(alpha)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x0 + c * px + 1, y0 + r * px + 1, px - 2, px - 2), 1.5, 1.5)


# --------------------------------------------------------------------------- #
# Canvas + window
# --------------------------------------------------------------------------- #

class SkinCanvas(QWidget):
    W, H = W, H

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.S = getattr(owner, "SCALE", 1.0)      # whole-device scale (art is drawn at S=1)
        self.SW, self.SH = round(self.W * self.S), round(self.H * self.S)
        self.setFixedSize(self.SW, self.SH)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAutoFillBackground(False)
        self._cache: QPixmap | None = None

    def shape_mask(self) -> QRegion:
        """Region covering only the drawn device (+3px so soft edges survive).

        Used as a window mask so nothing outside the tamagotchi is ever painted,
        even on systems where per-pixel window transparency isn't available.
        """
        W, H = self.SW, self.SH
        src = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
        src.fill(Qt.transparent)
        p = QPainter(src)
        p.drawPixmap(0, 0, self._render_static(dpr=1.0))
        p.end()
        dil = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
        dil.fill(Qt.transparent)
        p = QPainter(dil)
        for dx, dy in ((0, 0), (3, 0), (-3, 0), (0, 3), (0, -3), (2, 2), (-2, 2), (2, -2), (-2, -2)):
            p.drawImage(dx, dy, src)
        p.end()
        bm = QBitmap.fromImage(dil.createAlphaMask(Qt.ThresholdAlphaDither))
        return QRegion(bm)

    def _render_static(self, dpr: float | None = None) -> QPixmap:
        dpr = dpr or self.devicePixelRatioF()
        pm = QPixmap(int(self.SW * dpr), int(self.SH * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.S, self.S)
        self.paint_device(p)
        p.end()
        return pm

    def paint_device(self, p: QPainter):
        for side in (-1, 1):
            outer, holes = wing_path(side)
            solid = outer
            for h in holes:
                solid = solid.subtracted(h)
            paint_chrome(p, solid)
            for h in holes:
                p.strokePath(h, QPen(QColor("#2b2838"), 1.4))
            # wing sheen
            paint_specular(p, 60 if side < 0 else W - 60, 330, 10, 40, 120)
        paint_chrome(p, neck_path())
        paint_chrome(p, body_path())
        paint_chrome(p, head_path())
        # ear inner lines
        p.setPen(QPen(QColor(255, 255, 255, 150), 2))
        p.setBrush(Qt.NoBrush)
        for side in (-1, 1):
            x = lambda v: 380 + side * (v - 380)  # noqa: E731
            e = QPainterPath()
            e.moveTo(x(190), 82)
            e.quadTo(x(184), 40, x(198), 30)
            p.drawPath(e)
        paint_specular(p, 250, 58, 40, 7)
        paint_specular(p, 200, 312, 50, 6)
        paint_specular(p, 548, 312, 40, 5, 140)
        paint_specular(p, 94, 500, 6, 60, 110)
        paint_lcd(p, head_screen())
        paint_lcd(p, body_path(26))
        paint_gem(p, 186, 304)
        paint_gem(p, 574, 304)
        # little bolt dots on neck
        for x in (338, 422):
            p.setPen(QPen(QColor("#2b2838"), 1))
            p.setBrush(QColor("#d8d7e6"))
            p.drawEllipse(QPointF(x, 284), 4, 4)
        paint_doodles(p)

    def paint_empty(self, p: QPainter, cx: float, cy: float):
        paint_mascot(p, cx, cy, 9, 85)

    def paintEvent(self, _ev):
        if self._cache is None or self._cache.devicePixelRatio() != self.devicePixelRatioF():
            self._cache = self._render_static()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        table = getattr(self.owner, "table", None)
        if table is not None and table.isVisibleTo(self) and table.rowCount() == 0:
            p.setRenderHint(QPainter.Antialiasing)
            g = table.geometry()
            self.paint_empty(p, g.center().x(), g.center().y() + table.horizontalHeader().height() / 2)
        p.end()

    @Slot()
    def refresh(self, *args):
        self.update()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            wh = self.window().windowHandle()
            if wh is not None:
                wh.startSystemMove()


def stylesheet(body: str, title: str, pal: dict | None = None) -> str:
    c = pal or KITTY_PAL
    INK, INK_DIM, PINK, LCD = c["ink"], c["dim"], c["pink"], c["lcd"]
    IR, PR = c["ink_rgb"], c["pink_rgb"]
    return f"""
    * {{ font-family: "{body}"; font-size: 19px; color: {INK}; }}
    QMainWindow, QWidget#skinRoot, QWidget#pane {{ background: transparent; border: none; }}
    QLabel {{ background: transparent; }}
    QLabel#title {{ font-family: "{title}"; font-size: 15px; color: {INK}; letter-spacing: 1px; }}
    QLabel#dim, QLabel#footer {{ color: {INK_DIM}; }}
    QLabel#footer {{ font-size: 15px; }}
    QLineEdit, QComboBox, QDoubleSpinBox {{
        background: {c["field"]}; border: 1px dashed {INK_DIM};
        border-radius: 6px; padding: 1px 6px; selection-background-color: {INK};
        selection-color: {LCD};
    }}
    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {INK}; }}
    QComboBox::drop-down {{ border: none; width: 18px; }}
    QComboBox::down-arrow {{ image: none; width: 0; height: 0;
        border-left: 5px solid transparent; border-right: 5px solid transparent;
        border-top: 6px solid {INK}; margin-right: 6px; }}
    QComboBox QAbstractItemView {{ background: {LCD}; border: 1px solid {INK};
        selection-background-color: {INK}; selection-color: {LCD}; outline: none; }}
    QPushButton {{
        background: rgba({IR}, 26); border: 2px solid {INK_DIM};
        border-radius: 11px; padding: 2px 10px;
    }}
    QPushButton:hover {{ border-color: {INK}; background: rgba({IR}, 60); }}
    QPushButton:pressed {{ background: {INK}; color: {LCD}; }}
    QPushButton:disabled {{ color: {c["disabled"]}; border-color: {c["disabled_border"]}; background: transparent; }}
    QPushButton#big {{ font-family: "{title}"; font-size: 15px; border-radius: 14px;
        border: 2px solid {INK}; background: rgba({IR}, 45); }}
    QPushButton#big:hover {{ background: rgba({PR}, 70); border-color: {PINK}; }}
    QPushButton#danger {{ font-size: 16px; padding: 0 10px; border-radius: 9px;
        border: 1px solid {PINK}; color: {PINK}; background: rgba({PR}, 20); }}
    QPushButton#danger:hover {{ background: rgba({PR}, 70); color: {INK}; }}
    QPushButton#tiny {{ font-family: "{title}"; font-size: 12px; padding: 0; border-radius: 6px;
        border: 1px solid {INK_DIM}; min-width: 20px; max-width: 20px; min-height: 18px; max-height: 18px; }}
    QCheckBox {{ spacing: 6px; background: transparent; }}
    QCheckBox::indicator {{ width: 12px; height: 12px; border: 1px solid {INK}; border-radius: 2px; }}
    QCheckBox::indicator:checked {{ background: {INK}; }}
    QCheckBox:disabled {{ color: {c["disabled"]}; }}
    QTableWidget {{ background: transparent; border: 1px dashed {INK_DIM}; border-radius: 8px;
        gridline-color: rgba({IR}, 40); selection-background-color: rgba({PR}, 70);
        selection-color: {INK}; }}
    QTableWidget::item {{ padding: 0 4px; }}
    QHeaderView {{ background: transparent; border: none; }}
    QTableCornerButton::section {{ background: transparent; border: none; }}
    QHeaderView::section {{ background: rgba({IR}, 32); border: none;
        border-bottom: 1px solid {INK_DIM}; padding: 1px 4px; font-family: "{title}"; font-size: 12px; }}
    QProgressBar {{ background: transparent; border: 1px solid {INK_DIM}; border-radius: 3px;
        text-align: center; font-size: 16px; margin: 3px; }}
    QProgressBar::chunk {{ background: {INK}; width: 5px; margin: 1px; }}
    QPlainTextEdit {{ background: transparent; border: 1px dashed {INK_DIM}; border-radius: 8px;
        font-size: 15px; color: {INK_DIM}; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {INK_DIM}; border-radius: 3px; min-height: 20px; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {INK_DIM}; border-radius: 3px; min-width: 20px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    QToolTip {{ background: {LCD}; color: {INK}; border: 1px solid {INK}; }}
    QMessageBox {{ background: {LCD}; }}
    QMessageBox QPushButton {{ min-width: 70px; }}
    """


def _row(*widgets, stretch_index=None, spacing=6) -> QWidget:
    w = QWidget()
    w.setObjectName("pane")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for i, x in enumerate(widgets):
        if x is None:
            lay.addStretch(1)
        else:
            lay.addWidget(x, 1 if i == stretch_index else 0)
    return w


class SkinnedWindow(MainWindow):
    """Same features as MainWindow, different body. Subclasses swap CANVAS/PAL/LAYOUT."""

    CANVAS = SkinCanvas
    PAL = KITTY_PAL
    TITLE = "★ very rare grabber ★"
    # widget rects (x, y, w, h) in canvas coordinates
    LAYOUT = {
        "titlebar": (228, 86, 304, 24), "url": (204, 116, 352, 30), "format": (204, 152, 352, 30),
        "download": (262, 192, 236, 36), "save": (134, 338, 492, 28), "login": (124, 372, 500, 28),
        "gif": (124, 406, 512, 28), "table": (124, 442, 512, 214), "log": (140, 662, 480, 62),
        "buttons": (134, 732, 492, 30), "footer": (190, 768, 380, 20),
    }
    STATUS_COL = 150
    FOOTER_TAIL = "  ·  only save what you have rights to"
    GIF_HINT = True
    SCALE = 1.0
    PROGRESS_COL = 84

    def _build_ui(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAutoFillBackground(False)
        body_font, title_font = load_fonts()
        css = self.make_css(body_font, title_font)
        if self.SCALE != 1.0:  # shrink every px value (fonts, paddings, radii) with the window
            css = re.sub(r"(\d+)px", lambda m: f"{max(1, round(int(m.group(1)) * self.SCALE))}px", css)
        self.setStyleSheet(css)
        px = self._px
        L = self.LAYOUT

        canvas = self.CANVAS(self)
        canvas.setObjectName("skinRoot")
        self.canvas = canvas

        def place(widget, *rect):
            x, y, w, h = rect[0] if len(rect) == 1 else rect
            widget.setParent(canvas)
            widget.setGeometry(px(x), px(y), px(w), px(h))
            return widget

        # ---- head screen: title bar, link, format, download
        title = QLabel(self.TITLE)
        title.setObjectName("title")
        mini = QPushButton("_")
        mini.setObjectName("tiny")
        mini.setToolTip("Minimize")
        mini.clicked.connect(self.showMinimized)
        close = QPushButton("x")
        close.setObjectName("tiny")
        close.setToolTip("Close")
        close.clicked.connect(self.close)
        place(_row(title, None, mini, close), L["titlebar"])

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("paste a youtube / x / insta link ♥")
        self.url_edit.returnPressed.connect(self._add_job)
        paste = QPushButton("paste")
        paste.clicked.connect(self._paste)
        place(_row(self.url_edit, paste, stretch_index=0), L["url"])

        self.format_combo = QComboBox()
        self.format_combo.addItems(list(FORMATS.keys()))
        self.quality_combo = QComboBox()
        self.quality_label = QLabel("qual:")
        self.quality_label.setObjectName("dim")
        place(_row(self.format_combo, self.quality_label, self.quality_combo, stretch_index=0),
              L["format"])
        self.quality_combo.setMinimumWidth(px(140))

        self.download_btn = QPushButton("★ DOWNLOAD ★")
        self.download_btn.setObjectName("big")
        self.download_btn.clicked.connect(self._add_job)
        place(self.download_btn, L["download"])

        # ---- body screen
        lab = lambda t: self._dim(t)  # noqa: E731
        self.out_edit = QLineEdit()
        browse = QPushButton("…")
        browse.clicked.connect(self._browse)
        place(_row(lab("save to:"), self.out_edit, browse, stretch_index=1), L["save"])

        self.cookies_combo = QComboBox()
        self.cookies_combo.addItems(BROWSERS)
        self.cookies_combo.setToolTip(
            "Use your browser's login for posts that need sign-in\n"
            "(age-restricted YouTube videos, protected/sensitive X posts).")
        self.meta_check = QCheckBox("tag title/artist")
        self.meta_check.setChecked(True)
        login_row = _row(lab("login from:"), self.cookies_combo, None, self.meta_check)
        if "login" in L:
            place(login_row, L["login"])
        else:  # simplified skin: defaults stay (no browser login, metadata on)
            login_row.setParent(canvas)
            login_row.hide()

        # GIF row and a hint that shares its slot
        self.gif_fps = QComboBox()
        self.gif_fps.addItems(GIF_FPS)
        self.gif_fps.setCurrentText("15 fps")
        self.gif_fps.setMinimumWidth(px(80))
        self.gif_start = QDoubleSpinBox()
        self.gif_start.setRange(0, 36000)
        self.gif_start.setDecimals(1)
        self.gif_start.setSuffix(" s")
        self.gif_dur = QDoubleSpinBox()
        self.gif_dur.setRange(0, 600)
        self.gif_dur.setDecimals(1)
        self.gif_dur.setValue(10)
        self.gif_dur.setSuffix(" s")
        self.gif_dur.setSpecialValueText("all")
        self.gif_dur.setToolTip("0 = whole clip (long GIFs get very large)")
        for sb in (self.gif_start, self.gif_dur):
            sb.setButtonSymbols(QAbstractSpinBox.NoButtons)
            sb.setFixedWidth(px(70))
        self.gif_box = place(_row(lab("gif:"), self.gif_fps, lab("start"), self.gif_start,
                                  lab("length"), self.gif_dur, None), L["gif"])
        self.gif_label = QLabel("✧ gif options show up when you pick GIF ✧")
        self.gif_label.setObjectName("dim")
        self.gif_label.setAlignment(Qt.AlignCenter)
        place(self.gif_label, L["gif"])

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["TITLE", "FMT", "STATUS", "%"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(COL_TITLE, QHeaderView.Stretch)
        hh.setSectionResizeMode(COL_FORMAT, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(COL_STATUS, QHeaderView.Interactive)
        hh.setSectionResizeMode(COL_PROGRESS, QHeaderView.Fixed)
        self.table.setColumnWidth(COL_STATUS, px(self.STATUS_COL))
        self.table.setColumnWidth(COL_PROGRESS, px(self.PROGRESS_COL))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(px(26))
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.table.setToolTip("double-click a finished download to show it")
        self.table.viewport().setAutoFillBackground(False)
        if "table" in L:
            place(self.table, L["table"])
        else:  # compact skin: keep the model for the queue logic, show a status line instead
            self.table.setParent(canvas)
            self.table.hide()
        m = self.table.model()
        m.rowsInserted.connect(canvas.refresh)
        m.rowsRemoved.connect(canvas.refresh)
        m.modelReset.connect(canvas.refresh)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setPlaceholderText("~ log ~")
        if "log" in L:
            place(self.log_view, L["log"])
        else:
            self.log_view.setParent(canvas)
            self.log_view.hide()

        self.cancel_btn = QPushButton("cancel")
        self.cancel_btn.clicked.connect(self._cancel)
        self.cancel_btn.setEnabled(False)
        self.clear_btn = QPushButton("clear")
        self.clear_btn.clicked.connect(self._clear_finished)
        open_btn = QPushButton("open folder")
        open_btn.clicked.connect(lambda: self._open_path(self.out_edit.text()))
        self.uninstall_btn = QPushButton("uninstall the app")
        self.uninstall_btn.setObjectName("danger")
        self.uninstall_btn.setToolTip("Delete this app from your computer (your downloads are kept)")
        self.uninstall_btn.clicked.connect(self._uninstall)
        btns = [None, self.cancel_btn, self.clear_btn, open_btn] if "table" in L else \
            [None, self.cancel_btn, open_btn]
        if "table" not in L:
            self.clear_btn.setParent(canvas)
            self.clear_btn.hide()
        if "now" in L:
            self.now_label = QLabel()
            self.now_label.setAlignment(Qt.AlignCenter)
            self.now_bar = QProgressBar()
            self.now_bar.setRange(0, 100)
            self.now_bar.setValue(0)
            self.now_bar.setTextVisible(False)
            self.now_bar.setFixedHeight(px(14))
            place(self.now_label, L["now"])
            place(self.now_bar, L["bar"])
            self._now_title = ""
            self._set_now("~ paste a link and hit download ~", "")
        if "uninstall" in L:
            place(self.uninstall_btn, L["uninstall"])
        else:
            btns.append(self.uninstall_btn)
        place(_row(*btns, None, spacing=10), L["buttons"])

        self.footer = QLabel()
        self.footer.setObjectName("footer")
        self.footer.setAlignment(Qt.AlignCenter)
        if "footer" in L:
            place(self.footer, L["footer"])
        else:
            self.footer.setParent(canvas)
            self.footer.hide()
        self._title_label = title

        self.setCentralWidget(canvas)
        self.setFixedSize(canvas.SW, canvas.SH)
        self.setMask(canvas.shape_mask())

        self.format_combo.currentTextChanged.connect(self._on_format_changed)
        self._on_format_changed(self.format_combo.currentText())

    # ---- compact status line (skins without the queue table) -------------
    def _set_now(self, text: str, tip: str | None = None):
        if not hasattr(self, "now_label"):
            return
        more = len(self.queue)
        if more:
            text = f"{text}  (+{more} waiting)"
        fm = self.now_label.fontMetrics()
        self.now_label.setText(fm.elidedText(text, Qt.ElideMiddle, self.now_label.width() - 4))
        self.now_label.setToolTip(tip if tip is not None else text)

    @Slot(int, float, str)
    def _on_progress(self, row, pct, text):
        super()._on_progress(row, pct, text)
        if hasattr(self, "now_bar"):
            if pct < 0:
                self.now_bar.setRange(0, 0)
            else:
                self.now_bar.setRange(0, 100)
                self.now_bar.setValue(int(pct))
            name = self._now_title or "…"
            short = text.replace("Downloading · ", "")
            self._set_now(f"{name} · {short}", f"{name}\n{text}")

    @Slot(int, str)
    def _on_title(self, row, title):
        super()._on_title(row, title)
        self._now_title = title

    @Slot(int, bool, str)
    def _on_finished(self, row, ok, info):
        if hasattr(self, "now_bar"):
            self.now_bar.setRange(0, 100)
            self.now_bar.setValue(100 if ok else 0)
            if ok:
                self._set_now(f"✔ saved: {os.path.basename(info)}", info)
            elif info == "Cancelled":
                self._set_now("cancelled", "")
            else:
                self._set_now(f"✖ {info.splitlines()[0] if info else 'failed'}", info)
            self._now_title = ""
        super()._on_finished(row, ok, info)

    def make_css(self, body: str, title: str) -> str:
        return stylesheet(body, title, self.PAL)

    def _px(self, v: float) -> int:
        return round(v * self.SCALE)

    def _dim(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("dim")
        return lab

    def _on_format_changed(self, text: str):
        super()._on_format_changed(text)
        self.quality_label.setText("width:" if FORMATS.get(text) == "gif" else "qual:")
        # in the skin the hint takes the GIF row's place
        is_gif = FORMATS.get(text) == "gif"
        self.gif_box.setVisible(is_gif)
        self.gif_label.setVisible(not is_gif and self.GIF_HINT)

    def _check_tools(self):
        super()._check_tools()
        ff, dn = find_ffmpeg(), find_deno()
        self.footer.setText(f"ffmpeg {'♥' if ff else 'x'}  deno {'♥' if dn else 'x'}" + self.FOOTER_TAIL)
        self._title_label.setToolTip(f"ffmpeg: {'found' if ff else 'missing'} · deno: {'found' if dn else 'missing'}"
                                     "\nOnly download content you have the rights to.")


def paint_chrome3d(p: QPainter, path: QPainterPath, stops=SILVER, outline="#0b0b12",
                   bevel: float = 7.0, angle: float | None = None, shadow=True, light=(-1.0, -1.2)):
    """Chrome with real depth: cast shadow, base reflection bands, pillow shading,
    a lit/shaded bevel band along the edge and a crisp outline."""
    r = path.boundingRect()
    if shadow:
        for (dx, dy, a) in ((6, 11, 40), (3, 7, 60), (1, 3, 80)):
            p.fillPath(path.translated(dx, dy), QColor(0, 0, 0, a))
    g = QLinearGradient(*_grad_line(r, angle))
    for pos, c in stops:
        g.setColorAt(pos, QColor(c))
    p.fillPath(path, g)

    lx, ly = light
    p.save()
    p.setClipPath(path)
    # pillow shading: lit towards the light, dark on the far side
    far = QLinearGradient(QPointF(r.center().x() + lx * r.width() / 2, r.center().y() + ly * r.height() / 2),
                          QPointF(r.center().x() - lx * r.width() / 2, r.center().y() - ly * r.height() / 2))
    far.setColorAt(0, QColor(255, 255, 255, 60))
    far.setColorAt(0.5, QColor(0, 0, 0, 0))
    far.setColorAt(1, QColor(0, 0, 0, 120))
    p.fillRect(r, far)
    # bevel band: the edge of the shape, lit on the light side and shaded on the other
    st = QPainterPathStroker()
    st.setWidth(bevel * 2)
    st.setJoinStyle(Qt.MiterJoin)
    band = st.createStroke(path).intersected(path)
    bg = QLinearGradient(QPointF(r.left(), r.top()), QPointF(r.right(), r.bottom()))
    bg.setColorAt(0, QColor(255, 255, 255, 230))
    bg.setColorAt(0.35, QColor(255, 255, 255, 90))
    bg.setColorAt(0.6, QColor(0, 0, 0, 60))
    bg.setColorAt(1, QColor(0, 0, 0, 190))
    p.fillPath(band, bg)
    # thin inner highlight just inside the bevel
    inner = QPainterPathStroker()
    inner.setWidth(bevel * 2 + 2)
    ring = inner.createStroke(path).intersected(path).subtracted(band)
    p.fillPath(ring, QColor(255, 255, 255, 120))
    p.restore()
    p.strokePath(path, QPen(QColor(outline), 1.6))
