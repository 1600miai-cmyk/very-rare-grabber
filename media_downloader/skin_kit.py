"""The Very Rare design (default): the glossy round head from the design kit.

The shell artwork, button crops and positions come straight from the kit (media_downloader/kit/,
made by tools/make_theme.py). Every control sits inside the dark display; the lower rim
stays empty and, like the hair, drags the window.
"""
from __future__ import annotations

import json
import os

import threading

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Slot
from PySide6.QtGui import (QBitmap, QColor, QFont, QImage, QPainter, QPainterPath, QPalette, QPen, QPixmap,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QPushButton, QSlider, QTableWidget, QVBoxLayout, QWidget,
)

from .core import BROWSERS, FORMATS, GIF_FPS
from .gui import COL_FORMAT, COL_STATUS, COL_TITLE, MainWindow
from . import sound
from .motion import Spring, expo as ease_expo, preset_curve, release, soft as ease_soft  # D3 Motion

KIT = os.path.join(os.path.dirname(__file__), "kit")
ART = 1254                      # the kit is drawn on a 1254 x 1254 square
SIZE = 720                      # logical window size
S = SIZE / ART

CHARCOAL, CYAN, MINT, PINK = "#070b0e", "#05eded", "#e1ffff", "#ff64bd"
DIM = "#6fb9b9"
# The display is a terminal: outlined boxes, one phosphor colour per theme, a reverse-video
# title banner. Each theme has its own palette (the online preview uses the same values).
TERM = {
    # Default: the tube is a pale red, like the inside of the mouth (the phosphor stays mint)
    "Default": dict(bg="#1c0d15", core="#5e3448", fg="#9ff5e6", dim="#4f9d92", hi="#e3fffa",
                    line="#2f7d74", hot="#ff64bd", hot_glow="#59ff64bd", glow="#3850ffdc",
                    ok="#7dff9b", ban="#5effc9", ban_glow="#a65effc9", ban_ink="#032019",
                    box="#8c1c0d15", lit="#595effc9", panel="#1c0d15", crt=True),
    "TETO": dict(bg="#13040b", core="#3a1226", fg="#ffb8d6", dim="#a8607f", hi="#fff0f6",
                 line="#8a3d5f", hot="#5effc9", hot_glow="#595effc9", glow="#3dff78b4",
                 ok="#7dff9b", ban="#ff86b4", ban_glow="#99ff86b4", ban_ink="#2a0614",
                 box="#8c13040b", lit="#59ff86b4", panel="#1a0711", crt=True),
    # OLED: one simple rule, everything black and cyan, flat (no glow, no glass)
    "OLED": dict(bg="#000000", core="#000000", fg="#05eded", dim="#0a8e92", hi="#9ffcff",
                 line="#05eded", hot="#05eded", hot_glow="#00000000", glow="#00000000",
                 ok="#9ffcff", ban="#000000", ban_glow="#00000000", ban_ink="#05eded",
                 box="#000000", lit="#00000000", panel="#000000", crt=False),
}
T = dict(TERM["Default"])          # the current theme's palette
PHOS, PHOS_DIM, PHOS_HI, PHOS_LINE = T["fg"], T["dim"], T["hi"], T["line"]
CRT_BG, CRT_CORE, GLOW = T["bg"], T["core"], T["fg"]

with open(os.path.join(KIT, "layout.json")) as _f:
    LAYOUT: dict[str, list[int]] = json.load(_f)


def px(v: float) -> int:
    return round(v * S)


# Inside the display: a tighter layout in window pixels (the display spans x 115-607, y 190-551).
# Rows sit on an even rhythm; everything snaps to whole pixels so the bitmap font stays crisp.
SCREEN_LAYOUT = {
    "title": (122, 201, 476, 31),
    "url": (122, 244, 378, 38), "paste": (506, 244, 92, 38),
    "format": (122, 288, 235, 38), "quality": (363, 288, 235, 38),
    "saveLabel": (124, 332, 60, 36), "destination": (122, 332, 418, 36), "browse": (546, 332, 52, 36),
    "download": (122, 374, 476, 44),
    # status text sits inside the progress bar (Ready, COMPLETED !, errors); while a
    # download runs the bar is alone and just fills
    "progress": (122, 426, 476, 30),
    "filename": (132, 429, 290, 24), "stat": (400, 429, 188, 24),
    "size": (124, 477, 200, 22), "percent": (328, 477, 100, 22), "speed": (400, 477, 196, 22),
    "cancel": (158, 466, 196, 36), "openFolder": (362, 466, 200, 36),
    "update": (176, 504, 160, 26),          # centred under CANCEL
    "secretClose": (126, 206, 30, 30),
    "secretVolume": (162, 208, 124, 26),
    "uninstall": (382, 504, 160, 26),       # centred under OPEN FOLDER
}
PIXEL_FONT = "Glass TTY Solid"    # Glass TTY VT220 (public domain) with its scan gaps filled
                                   # (tools/make_solid_font.py): the CRT overlay draws the scanlines
FALLBACK_FONT = "Departure Mono"  # only for the few signs the VT220 set lacks (… ↓ →)
FONT_PX = 21                       # terminal text (its dot grid is 20 per em)
SMALL_PX, TINY_PX, BIG_PX = 18, 16, 23   # numbers; small signs; DOWNLOAD
LINK_PX = 20                       # Update / Uninstall
# DEC "dot stretching": the VT100/VT220 lengthened every lit dot by one more along the
# scanline (a row OR'd with itself shifted right), so thin strokes still lit the phosphor.
# Qt's synthetic bold does exactly that: the glyph drawn again 1 px to the right.
DOT_STRETCH = False             # baked into the font file instead (Qt ignored the synthetic bold)


def load_pixel_font() -> str:
    from PySide6.QtGui import QFont, QFontDatabase
    here = os.path.join(os.path.dirname(__file__), "fonts")
    fams = []
    for name in ("GlassTTY-Solid.ttf", "DepartureMono-Regular.ttf"):
        fid = QFontDatabase.addApplicationFont(os.path.join(here, name))
        fams.append((QFontDatabase.applicationFontFamilies(fid) or [None])[0] if fid >= 0 else None)
    main, spare = fams
    if main and spare:
        QFont.insertSubstitution(main, spare)
    return main or spare or "Monospace"


TITLE_TEXT = "VERY RARE GRABBER"
TITLE_SPACING = 2                  # px between letters: the title spans what it used to
TITLE_FACE = "glass"               # "glass" (Glass TTY VT220, like the rest) or "rarecrt"
TITLE_GLASS_PX, TITLE_GLASS_SPACING = 28, 6   # 17 letters x (14 + 6) px: as wide as before
TITLE_BANNER_PX, TITLE_BANNER_SPACING = 25, 5   # the reverse-video title banner
TITLE_PX = 22                      # Rare CRT (the artist's own title face): 13 px advance at 16 px
# title phosphor + halo per theme, from the font pack (halo alpha as in its CSS)
TITLE_COLOURS = {"Default": ("#baffed", (0x48, 0xff, 0xd6, 0x77)),
                 "TETO": ("#ffeaf1", (0xff, 0x83, 0xac, 0x80)),
                 "OLED": ("#05eded", (0x05, 0xed, 0xed, 0x66))}


def load_title_font() -> str | None:
    from PySide6.QtGui import QFontDatabase
    fid = QFontDatabase.addApplicationFont(os.path.join(os.path.dirname(__file__), "fonts", "RareCRT.ttf"))
    fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
    return fams[0] if fams else None


def pixel_font(family: str, size: int = FONT_PX):
    from PySide6.QtGui import QFont
    f = QFont(family)
    f.setFamilies([family, FALLBACK_FONT])
    f.setPixelSize(size)
    f.setHintingPreference(QFont.PreferNoHinting)
    f.setBold(DOT_STRETCH)
    return f


def rect(name: str) -> tuple[int, int, int, int]:
    if name in SCREEN_LAYOUT:
        return SCREEN_LAYOUT[name]
    x, y, w, h = LAYOUT[name]
    return px(x), px(y), px(w), px(h)


# ---- themes: each is a folder with its own shell drawing, round buttons and mouth outline
# (made by tools/make_theme.py); everything else (screen widgets, fonts) is shared.
THEME_DIRS = {"Default": KIT, "TETO": os.path.join(KIT, "teto"), "OLED": os.path.join(KIT, "oled")}
THEME_NAMES = {"Default": "miku", "TETO": "teto", "OLED": "miku"}
THEME = "Default"
ART_DIR = KIT


def load_mouth(folder: str):
    with open(os.path.join(folder, "mouth.json")) as f:
        return [tuple(p) for p in json.load(f)]


MOUTH = load_mouth(KIT)    # the display's outline in kit pixels, traced from shell.png


def screen_path() -> QPainterPath:
    """The whole black mouth, in window pixels: a smooth curve through MOUTH."""
    pts = [QPointF(x * S, y * S) for x, y in MOUTH]
    n = len(pts)
    mid = lambda a, b: QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)  # noqa: E731
    path = QPainterPath(mid(pts[-1], pts[0]))
    for i in range(n):
        path.quadTo(pts[i], mid(pts[i], pts[(i + 1) % n]))
    path.closeSubpath()
    return path


SCREEN = screen_path()
DONE = "COMPLETED !"
EATING = "miku is eating, wait a little"   # status line while a download runs


def saved_theme() -> str:
    from PySide6.QtCore import QSettings
    name = str(QSettings("VeryRareGrabber", "VeryRareGrabber").value("ui/theme", "Default"))
    return name if name in THEME_DIRS else "Default"


OLED = False


def set_theme(name: str) -> None:
    """Switch the art the next window is built with (shell, round buttons, display outline)."""
    global THEME, ART_DIR, MOUTH, SCREEN, EATING, OLED
    if name not in THEME_DIRS:
        name = "Default"
    THEME, ART_DIR = name, THEME_DIRS[name]
    OLED = name == "OLED"
    T.clear()
    T.update(TERM[name])
    globals().update(PHOS=T["fg"], PHOS_DIM=T["dim"], PHOS_HI=T["hi"], PHOS_LINE=T["line"],
                     CRT_BG=T["bg"], CRT_CORE=T["core"], GLOW=T["fg"])
    MOUTH = load_mouth(ART_DIR)
    SCREEN = screen_path()
    EATING = f"{THEME_NAMES[name]} is eating, wait a little"
# the tongue (window px): a round dome, centred, its lower half hidden below the display
PREVIEW_DIM = 0.75  # how much the display darkens the thumbnail so the controls stay readable


def mix(a: QColor, b: QColor, t: float) -> QColor:
    if t <= 0:
        return QColor(a)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t), round(a.alpha() + (b.alpha() - a.alpha()) * t))


def human_size(n: int) -> str:
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n} B"


def kit_pixmap(name: str) -> QPixmap:
    """A kit image from the current theme, or the shared kit when the theme has none."""
    path = os.path.join(ART_DIR, name + ".png")
    if not os.path.exists(path):
        path = os.path.join(KIT, name + ".png")
    return QPixmap(path)


# --------------------------------------------------------------------------- #
# Widgets
# --------------------------------------------------------------------------- #

class HoverGrow:
    """Mixin: on hover the button eases up a little in size (about its centre) and picks up a
    soft shine; it eases back on leave. Pure geometry + paint, no graphics effects."""

    GROW = 0.06          # +6% at full hover
    PRESS = 0.045        # -4.5% while held down

    def _hover_init(self):
        self._base = None
        self._amt = 0.0                         # hover amount, 0..1 (drives the shine)
        self._hover = Spring(0.0, "settle")     # D3 Motion springs: settle in, fade out
        self._press = Spring(0.0, "follow")     # follows the finger, no lag
        self._clock = None
        self._spring_timer = QTimer(self)
        self._spring_timer.setTimerType(Qt.PreciseTimer)
        self._spring_timer.setInterval(8)       # ~120 fps steps; idle once settled
        self._spring_timer.timeout.connect(self._spring_step)

    def _kick(self):
        import time
        if self._base is None:
            self._base = QRectF(self.geometry())
        if not self._spring_timer.isActive():
            self._clock = time.monotonic()
            self._spring_timer.start()

    def _hover_to(self, target: float):
        self._hover.to(target, "settle" if target > 0 else "fade")
        self._kick()
        if target > 0:
            self.raise_()
            parent = self.parentWidget()
            if parent is not None:          # an open popup's dimmer stays above everything
                for d in parent.findChildren(Dimmer, options=Qt.FindDirectChildrenOnly):
                    d.raise_()
            win = self.window()
            if hasattr(win, "keep_cards_on_top"):
                win.keep_cards_on_top()         # a card on the display stays above everything

    def _press_to(self, target: float):
        self._press.to(target, "follow" if target > 0 else "settle")
        self._kick()

    def _spring_step(self):
        import time
        now = time.monotonic()
        dt, self._clock = now - (self._clock or now), now
        h = self._hover.step(dt)
        pr = self._press.step(dt)
        if self._hover.settled() and self._press.settled():
            self._spring_timer.stop()
            self._hover.snap(self._hover.target)
            self._press.snap(self._press.target)
            h, pr = self._hover.x, self._press.x
        self._hover_step(h, pr)

    def _hover_step(self, v, press: float = 0.0):
        self._amt = max(0.0, min(1.0, float(v)))
        b = self._base
        k = 1 + self.GROW * float(v) - self.PRESS * press
        w, h = b.width() * k, b.height() * k
        self.setGeometry(QRectF(b.center().x() - w / 2, b.center().y() - h / 2, w, h).toRect())
        self.update()

    def mousePressEvent(self, ev):
        if self.isEnabled():
            self._press_to(1.0)
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._press_to(0.0)
        super().mouseReleaseEvent(ev)

    def enterEvent(self, ev):
        if self.isEnabled():
            self._hover_to(1.0)
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self._hover_to(0.0)
        super().leaveEvent(ev)

    def changeEvent(self, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.EnabledChange and not self.isEnabled() and self._amt:
            self._hover_to(0.0)
        super().changeEvent(ev)

    def _paint_shine(self, p: QPainter, shape: QPainterPath):
        """A faint diagonal sheen, strongest at full hover."""
        if self._amt <= 0.01 or not self.isEnabled():
            return
        from PySide6.QtGui import QLinearGradient
        r = shape.boundingRect()
        if OLED:    # flat black buttons: a faint cyan glow inside the outline, no white sheen
            glow = QColor("#05eded")
            glow.setAlpha(round(34 * self._amt))
            inner = QPainterPath()
            inner.addEllipse(r.adjusted(2.5, 2.5, -2.5, -2.5)) if getattr(self, "shape", "") == "round" \
                else inner.addRoundedRect(r.adjusted(2, 2, -2, -2), r.height() / 2 - 2, r.height() / 2 - 2)
            p.fillPath(inner, glow)
            return
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        a = round(70 * self._amt)
        g.setColorAt(0.0, QColor(255, 255, 255, a))
        g.setColorAt(0.45, QColor(255, 255, 255, a // 4))
        g.setColorAt(0.55, QColor(255, 255, 255, 0))
        g.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(shape, g)


class ArtButton(HoverGrow, QAbstractButton):
    """A button drawn with its crop from the kit; hover brightens, press darkens."""

    def __init__(self, name: str, tip: str, shape: str = "pill", parent=None, art: str = ""):
        super().__init__(parent)
        self.setObjectName(name)
        self.shape = shape          # "round", "pill" or "text"
        self._hover_init()
        if shape == "round":
            self.GROW = 0.09
        self._pm = phosphor(kit_pixmap(art or name)) if shape == "text" else kit_pixmap(art or name)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)          # no pink focus ring on the shell buttons
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(self._pm.width(), self._pm.height())

    # the button's own ring inside its crop (crop pixels): the rest of the crop is shell rim,
    # which must not be enlarged with the button
    RINGS = {"queue": (10, 7, 115, 120), "info": (10, 7, 115, 120), "stats": (9, 7, 115, 120)}

    def _oled_ring(self):
        """OLED: the cyan outline drawn around the button (crop pixels: centre x, centre y,
        outer radius), measured by tools/find_rings.py into the theme's rings.json."""
        if getattr(self, "_oled_ring_cache", None) is None:
            name = "info" if self.objectName() == "queue" else self.objectName()
            try:
                with open(os.path.join(ART_DIR, "rings.json")) as f:
                    self._oled_ring_cache = tuple(json.load(f)[name])
            except (OSError, KeyError, ValueError):
                w, h = self._pm.width(), self._pm.height()
                self._oled_ring_cache = (w / 2, h / 2, min(w, h) / 2 - 3)
        return self._oled_ring_cache

    def _ring_rect(self) -> QRectF:
        if OLED and self.shape == "round":
            cx, cy, r = self._oled_ring()
            sx, sy = self.width() / self._pm.width(), self.height() / self._pm.height()
            return QRectF((cx - r) * sx, (cy - r) * sy, 2 * r * sx, 2 * r * sy)
        ring = self.RINGS.get(self.objectName())
        if not ring:
            return QRectF(self.rect()).adjusted(3, 3, -3, -3)
        sx, sy = self.width() / self._pm.width(), self.height() / self._pm.height()
        x, y, w, h = ring
        return QRectF(x * sx, y * sy, w * sx, h * sy)

    def _round_art(self) -> QPixmap:
        """The crop scaled to the current size and cut to an anti-aliased circle (cached)."""
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr)
        if getattr(self, "_round_key", None) != key:
            pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            q.setPen(Qt.NoPen)
            q.setBrush(Qt.white)
            ring = self._ring_rect()
            line = 3.4 * self.width() / self._pm.width() if OLED else 0.0   # OLED outline width
            cut = line * 1.8                                 # inside the outline, art only
            q.drawEllipse(ring.adjusted(cut, cut, -cut, -cut))  # soft-edged circle first...
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.drawPixmap(self.rect(), self._pm)              # ...then the art only inside it
            if OLED:    # the outline drawn here as one clean circle (the crop can clip it)
                q.setCompositionMode(QPainter.CompositionMode_SourceOver)
                q.setBrush(Qt.NoBrush)
                q.setPen(QPen(QColor("#05eded"), line))
                q.drawEllipse(ring.adjusted(line / 2, line / 2, -line / 2, -line / 2))
            q.end()
            self._round_key, self._round_pm = key, pm
        return self._round_pm

    def _shape_path(self) -> QPainterPath:
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = QPainterPath()
        if self.shape == "round":
            path.addEllipse(self._ring_rect())
        elif self.shape == "pill":
            path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        else:
            path.addRect(r)
        return path

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.shape == "round":
            p.drawPixmap(0, 0, self._round_art())
        else:
            p.drawPixmap(self.rect(), self._pm)
        shape = self._shape_path()
        if not self.isEnabled():
            p.fillPath(shape, QColor(7, 11, 14, 150))
        elif self.isDown():
            p.fillPath(shape, QColor(0, 0, 0, 60))
        else:
            self._paint_shine(p, shape)
        p.end()


def term_box(p: QPainter, r: QRectF, hot: bool = False, lit: float = 0.0, radius: float = 4):
    """The terminal's outlined box (what every control on the display is drawn as)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    p.fillPath(path, QColor(T["box"]))
    line = QColor(T["hot"] if hot else T["line"])
    if not hot and lit > 0:
        line = mix(line, QColor(T["fg"] if T["crt"] else T["hot"]), lit)
    if T["crt"]:                    # phosphor glow around the outline
        g = QColor(T["hot_glow"] if hot else T["lit"])
        a = g.alpha() * ((0.55 + 0.45 * lit) if hot else lit)
        for wdt, k in ((7, 0.35), (4, 0.6)):
            if a > 1:
                c = QColor(g)
                c.setAlpha(round(a * k))
                p.setPen(QPen(c, wdt))
                p.drawPath(path)
        if hot and lit > 0:         # hot box: a faint inner fill on hover
            c = QColor(T["hot"])
            c.setAlpha(round(30 * lit))
            p.fillPath(path, c)
    elif hot and lit > 0:
        c = QColor(T["hot"])
        c.setAlpha(round(28 * lit))
        p.fillPath(path, c)
    p.setPen(QPen(line, 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.restore()


def term_text(p: QPainter, r: QRectF, text: str, colour: QColor, font, align=Qt.AlignCenter,
              glow: bool = True):
    """Phosphor text: crisp letters with a soft smear left and right (CRT themes only)."""
    p.save()
    p.setFont(font)
    if glow and T["crt"]:
        g = QColor(T["glow"])
        p.setPen(g)
        for dx in (-2, 2):
            p.drawText(r.translated(dx, 0), align, text)
    p.setPen(colour)
    p.drawText(r, align, text)
    p.restore()


class PixelButton(HoverGrow, QAbstractButton):
    """Glossy cyan pill (the kit's button style) with a pixel-font label, or a pixel folder icon."""

    def __init__(self, text: str, tip: str, icon: str = "", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self._hover_init()
        self.GROW = 0.0             # terminal boxes light up on hover, they don't grow
        self.PRESS = 0.0
        self.pinkable = False       # the Download button: pink on hover/press, held while busy
        self._pink = 0.0
        self._held = False
        from PySide6.QtCore import QVariantAnimation
        self._fade = QVariantAnimation(self)    # a linear clock; the curve is applied below
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade_from = self._fade_to = 0.0
        # colour mixes on the D3 Motion 'soft' curve: critically damped, no flash
        self._fade.valueChanged.connect(
            lambda p: self._set_pink(self._fade_from + (self._fade_to - self._fade_from) * ease_soft(float(p))))
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _ev):
        """A terminal box: thin phosphor outline, text in the phosphor colour. Hover lights
        the outline; DOWNLOAD is the theme's hot colour with a glow."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isEnabled()
        hot = self.pinkable
        lit = max(self._amt, self._pink if hot else 0.0) if on else 0.0
        if self.isDown():
            lit = 1.0
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        if not on:
            p.setOpacity(0.35 if not hot else 0.5)
        term_box(p, r, hot=hot, lit=lit)
        ink = QColor(T["hi"] if hot else (T["fg"] if on else T["dim"]))
        if self.icon_name == "x":       # a pixel cross (the font's × fell back and looked broken)
            p.setRenderHint(QPainter.Antialiasing, False)
            u = 2
            n = 6
            x0 = round(self.width() / 2 - n * u / 2)
            y0 = round(self.height() / 2 - n * u / 2)
            for i in range(n):
                p.fillRect(x0 + i * u, y0 + i * u, u, u, ink)
                p.fillRect(x0 + (n - 1 - i) * u, y0 + i * u, u, u, ink)
        else:
            term_text(p, QRectF(self.rect()).adjusted(0, 1, 0, 1), self.text(), ink, self.font(),
                      Qt.AlignCenter, glow=on)
        if self.hasFocus() and self.focusReason_keyboard:      # only when reached with Tab
            pen = QPen(QColor(T["hi"]), 1, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 2, 2)
        p.end()

    focusReason_keyboard = False

    def _set_pink(self, v):
        self._pink = float(v)
        self.update()

    def _pink_to(self, target: float, ms: int):
        self._fade.stop()
        if ms <= 0:
            return self._set_pink(target)
        self._fade.setDuration(ms)
        self._fade_from, self._fade_to = self._pink, float(target)
        self._fade.start()

    def enterEvent(self, ev):
        if self.pinkable and self.isEnabled():
            self._pink_to(1.0, 120)
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        if self.pinkable and not self._held:
            self._pink_to(0.0, 0)                # hover only: straight back to blue
        super().leaveEvent(ev)

    def hold_pink(self):
        """A download started: stay pink until release_pink()."""
        self._held = True
        self._pink_to(1.0, 120)

    def release_pink(self):
        """Downloads finished: fade back to blue (unless the mouse is still on it)."""
        self._held = False
        if not self.underMouse():
            self._pink_to(0.0, 900)

    def focusInEvent(self, ev):
        self.focusReason_keyboard = ev.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(ev)


class VolumeControl(QWidget):
    """Small pixel speaker + segmented volume bar. Click the speaker to mute, click or drag
    the bar to set the level. Emits changed(float 0..1)."""

    from PySide6.QtCore import Signal
    changed = Signal(float)
    SEGS = 8

    def __init__(self, value: float = 1.0, parent=None):
        super().__init__(parent)
        self.value = value
        self._before_mute = value or 1.0
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Volume")
        self.setAttribute(Qt.WA_Hover)

    def _bar(self) -> QRectF:
        return QRectF(30, 6, self.width() - 38, self.height() - 12)

    def set_value(self, v: float, emit: bool = True):
        self.value = max(0.0, min(1.0, v))
        if self.value > 0:
            self._before_mute = self.value
        self.update()
        if emit:
            self.changed.emit(self.value)

    def _from_x(self, x: float):
        b = self._bar()
        self.set_value((x - b.left()) / b.width())

    def mousePressEvent(self, ev):
        x = ev.position().x()
        if x < 28:
            self.set_value(0.0 if self.value > 0 else self._before_mute)
        else:
            self._from_x(x)

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.LeftButton and ev.position().x() >= 28:
            self._from_x(ev.position().x())

    def wheelEvent(self, ev):
        self.set_value(self.value + (1 if ev.angleDelta().y() > 0 else -1) / self.SEGS)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QColor(PHOS_LINE))
        p.setBrush(QColor(26, 10, 18, 200))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setRenderHint(QPainter.Antialiasing, False)
        ink = QColor(PHOS_HI if self.underMouse() else PHOS)
        u = 2                                                   # one icon pixel
        x0, y0 = 9, round(r.center().y()) - 5 * u // 2 - 1
        for (x, y, w, h) in ((0, 2, 2, 2), (2, 1, 1, 4), (3, 0, 1, 6)):      # speaker
            p.fillRect(x0 + x * u, y0 + y * u, w * u, h * u, ink)
        if self.value <= 0:
            for i in range(4):                                                 # muted: an x
                p.fillRect(x0 + (5 + i) * u, y0 + (1 + i) * u, u, u, QColor(PINK))
                p.fillRect(x0 + (8 - i) * u, y0 + (1 + i) * u, u, u, QColor(PINK))
        else:
            p.fillRect(x0 + 5 * u, y0 + 2 * u, u, 2 * u, ink)                  # sound waves
            if self.value > 0.5:
                p.fillRect(x0 + 7 * u, y0 + 1 * u, u, 4 * u, ink)
        b = self._bar()                 # a plain slider: thin track, filled part, round knob
        p.setRenderHint(QPainter.Antialiasing)
        cy = b.center().y()
        track = QRectF(b.left(), cy - 2, b.width(), 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(track, 2, 2)
        kx = b.left() + b.width() * self.value
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(b.left(), cy - 2, kx - b.left(), 4), 2, 2)
        p.setBrush(QColor(T["hi"] if self.underMouse() else T["fg"]))
        p.drawEllipse(QPointF(kx, cy), 5, 5)
        p.end()


class WelcomeBox(QFrame):
    """The thank-you card on the display: solid tube colour, phosphor frame."""

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["line"]), 2))
        p.setBrush(QColor(T["panel"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        p.end()


class KitCombo(QComboBox):
    """A drop-down whose list opens at once, already in the screen's colours: no Qt slide
    (the little jump), no Windows fade or shadow, and no white first frame."""

    prefix = ""                 # a dim label inside the box, before the value (FMT, QUAL)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _ev):
        """A terminal box: dim prefix, the short value (MP4, 1080p) and a small arrow."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lit = 1.0 if (self.underMouse() or self.hasFocus()) and self.isEnabled() else 0.0
        if not self.isEnabled():
            p.setOpacity(0.4)
        term_box(p, QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75), lit=lit)
        r = QRectF(self.rect()).adjusted(9, 1, -12, 1)
        f = self.font()
        x = r.left()
        if self.prefix:
            term_text(p, r, self.prefix, QColor(T["dim"]), f, Qt.AlignLeft | Qt.AlignVCenter,
                      glow=False)     # a glow on the dim label read as blur
            x += self.fontMetrics().horizontalAdvance(self.prefix + " ")
        value = self.currentText().split(" (")[0]
        term_text(p, QRectF(x, r.top(), r.right() - x - 14, r.height()), value, QColor(T["hi"]), f,
                  Qt.AlignLeft | Qt.AlignVCenter)
        small = QFont(f)
        small.setPixelSize(TINY_PX)
        term_text(p, r, "▾", QColor(T["dim"]), small, Qt.AlignRight | Qt.AlignVCenter, glow=False)
        p.end()

    def showPopup(self):
        sound.play("click")
        QApplication.setEffectEnabled(Qt.UI_AnimateCombo, False)
        box = self.view().window()                 # the list's own top-level window
        if not getattr(self, "_kit_box", False):
            self._kit_box = True
            box.setWindowFlag(Qt.NoDropShadowWindowHint, True)
            for w in (box, self.view(), self.view().viewport()):
                pal = w.palette()
                for role in (QPalette.Window, QPalette.Base):
                    pal.setColor(role, QColor(T["bg"]))
                w.setPalette(pal)
                w.setAutoFillBackground(True)
            no_system_animation(box)
        super().showPopup()


class Dimmer(QWidget):
    """Darkens the app behind an open popup (like the web preview), only where the
    window has pixels: the shell art plus the display."""

    ALPHA = 150

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(canvas.rect())
        self._cache: QPixmap | None = None
        self._build(canvas.devicePixelRatioF())     # before showing: grabs the side buttons

    def paintEvent(self, _ev):
        dpr = self.devicePixelRatioF()
        if self._cache is None or self._cache.devicePixelRatio() != dpr:
            self._build(dpr)
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()

    def _build(self, dpr: float):
        if True:
            side = round(SIZE * dpr)
            pm = QPixmap(side, side)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            shell = kit_pixmap("shell").scaled(side, side, Qt.IgnoreAspectRatio,
                                               Qt.SmoothTransformation)
            shell.setDevicePixelRatio(dpr)  # else a scaled screen (Windows 125%, app size) misplaces it
            q.drawPixmap(0, 0, shell)
            q.fillPath(SCREEN, Qt.black)
            for b in self.parentWidget().findChildren(ArtButton):
                if b.isVisible():       # round side buttons are their own pictures
                    q.drawPixmap(b.geometry().topLeft(), b.grab())
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.fillRect(QRectF(0, 0, SIZE, SIZE), QColor(0, 0, 0, self.ALPHA))
            q.end()
            self._cache = pm


class KitPopup(QDialog):
    """A popup window with truly round corners: the window itself is see-through and the
    panel is painted here (a stylesheet radius alone leaves square black window corners)."""

    def __init__(self, parent):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._sounded = False

    # a button that opens a popup plays only the page sounds (no click sound)
    def showEvent(self, ev):
        sound.play("click")
        self._dim()
        super().showEvent(ev)

    def _dim(self):
        canvas = getattr(self.parent(), "canvas", None)
        if canvas is None or getattr(self, "_dimmer", None) is not None:
            return
        # the button that opened this popup never gets its mouse-leave (the popup takes the
        # mouse): settle every hover/press now so nothing stays grown and shiny
        for b in canvas.findChildren(QWidget):
            if isinstance(b, HoverGrow) and b._base is not None:
                b._hover_to(0.0)
                b._press_to(0.0)
        # (no dimmed backdrop any more: 1600miai-cmyk found it too buggy)

    def _undim(self):
        d = getattr(self, "_dimmer", None)
        self._dimmer = None
        if d is not None:
            d.hide()
            d.deleteLater()

    def done(self, r):
        self._page_closed()
        super().done(r)

    def hideEvent(self, ev):              # closed by a click outside
        self._page_closed()
        super().hideEvent(ev)

    def _page_closed(self):
        self._undim()
        if not self._sounded:
            self._sounded = True
            sound.play("click")

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width = 2
        p.setPen(QPen(QColor(T["line"]), width))
        p.setBrush(QColor(T["panel"]))
        half = width / 2
        p.drawRoundedRect(QRectF(self.rect()).adjusted(half, half, -half, -half), 6, 6)
        p.end()


class NotchSlider(QSlider):
    """A slider that snaps to a few steps, with a small notch drawn under each one."""

    HANDLE = 18

    def paintEvent(self, ev):
        super().paintEvent(ev)
        n = self.maximum() - self.minimum()
        if n <= 0:
            return
        p = QPainter(self)
        span = self.width() - self.HANDLE
        k = self.HANDLE / 18
        y = self.height() / 2 + 11 * k
        for i in range(n + 1):
            x = round(self.HANDLE / 2 + span * i / n) - 1
            on = i <= self.value() - self.minimum()
            p.fillRect(QRectF(x, y, max(3, round(3 * k)), round(6 * k)),
                       QColor(T["fg"] if on else T["line"]))
        p.end()


class SegmentBar(QWidget):
    """The kit's segmented cyan progress bar. value None = indeterminate (sweeping block)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value: float | None = 0.0
        self._shown = Spring(0.0, "follow")     # the fill chases the real value, no lag
        self._phase = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._fill = QTimer(self)
        self._fill.setTimerType(Qt.PreciseTimer)
        self._fill.setInterval(16)
        self._fill.timeout.connect(self._fill_step)
        self._fill_clock = 0.0
        self.faded = False      # text shown in the bar: the blocks step back behind it
        self.setAccessibleName("Download progress")

    def value(self):
        return self._value

    def setValue(self, v: float | None):
        self._value = v
        if v is None:
            self._timer.start(60)
        else:
            self._timer.stop()
            if v < self._shown.x - 0.5:         # a new download starts empty, at once
                self._shown.snap(v)
            else:
                import time
                self._shown.to(v)
                if not self._fill.isActive():
                    self._fill_clock = time.monotonic()
                    self._fill.start()
        self.update()

    def _fill_step(self):
        import time
        now = time.monotonic()
        self._shown.step(now - self._fill_clock)
        self._fill_clock = now
        if self._shown.settled(0.01):
            self._shown.snap(self._shown.target)
            self._fill.stop()
        self.update()

    def _tick(self):
        self._phase += 1
        self.update()

    def paintEvent(self, _ev):
        """Outlined bar filled with small phosphor blocks (7 px, 2 px apart)."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 2, 2)
        p.setRenderHint(QPainter.Antialiasing, False)
        inner = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        seg, gap = 7, 2
        step = seg + gap
        n = max(1, int((inner.width() + gap) // step))
        if self._value is None:
            span = max(3, n // 5)
            lit = [(self._phase + i) % (n + span) - span for i in range(span)]
        else:
            fill = inner.width() * max(0.0, min(100.0, self._shown.x)) / 100
            lit = [i for i in range(n) if i * step < fill]
        ink = QColor(T["hi"] if T["crt"] else T["fg"])
        if self.faded:
            p.setOpacity(0.2)
        if T["crt"]:
            g = QColor(T["glow"])
            for i in lit:
                if 0 <= i < n:
                    p.fillRect(QRectF(inner.left() + i * step - 1, inner.top() - 1, seg + 2, inner.height() + 2), g)
        for i in lit:
            if 0 <= i < n:
                w = seg
                if self._value is not None:
                    w = min(seg, inner.width() * max(0.0, min(100.0, self._shown.x)) / 100 - i * step)
                p.fillRect(QRectF(inner.left() + i * step, inner.top(), max(1.0, w), inner.height()), ink)
        p.end()


def phosphor(pm: QPixmap, color: str = PHOS) -> QPixmap:
    """Recolour a light-on-transparent crop in phosphor blue."""
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out


def soft(pm: QPixmap, k: int = 6) -> QPixmap:
    """Cheap blur (shrink, then grow smoothly) for phosphor bloom."""
    small = pm.scaled(max(1, pm.width() // k), max(1, pm.height() // k),
                      Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(pm.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def blue_tint(img: QImage) -> QImage:
    """A thumbnail as a monochrome blue phosphor picture."""
    g = img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_RGB32)
    p = QPainter(g)
    p.setCompositionMode(QPainter.CompositionMode_Multiply)
    p.fillRect(g.rect(), QColor(T["fg"]))
    p.end()
    return g


class CRTOverlay(QWidget):
    """Glass over the display: scanlines, an RGB aperture mask, vignette and a curved reflection.
    Sits above the controls but lets every click through."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        box = SCREEN.boundingRect().toAlignedRect()
        self.setGeometry(box)
        self._path = SCREEN.translated(-box.x(), -box.y())
        self._cache: QPixmap | None = None
        # idle life on a switched-on tube: text bleed, a slow refresh band, a faint flicker
        self._bleed: QPixmap | None = None
        self._bleed_at = 0.0
        self._grabbing = False
        self.skip: list[QWidget] = []   # fast-moving parts (progress bar) left out of the bleed
        self.still = False          # secret movie: no bleed/bloom (it left ghost frames)
        self._born = None
        self._idle = QTimer(self)
        self._idle.setInterval(83)              # ~12 fps is plenty for something this soft
        self._idle.timeout.connect(self._tick)
        if not OLED:
            self._idle.start()

    def refresh(self):
        """Take a fresh look at the display on the next tick (its text just changed)."""
        self._bleed_at = 0.0

    IDLE_BAND_S = 7.0       # seconds for the refresh band to roll top to bottom
    BLEED_EVERY = 0.9       # seconds between fresh looks at what's on screen

    def _tick(self):
        import time
        win = self.window()
        if not self.isVisible() or not win.isVisible() or win.isMinimized() or win.windowOpacity() < 0.5:
            return
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.platformName() != "offscreen" and not win.isActiveWindow():
            return                      # in the background: the tube holds still, no CPU
        now = time.monotonic()
        if self._born is None:
            self._born = now
        sig = self._layout_sig()
        if sig != getattr(self, "_sig", None):  # something appeared, moved or went away:
            self._sig = sig                     # look again now, never glow a stale picture
            self._bleed_at = 0.0
            self._watch()
        if getattr(self, "_dirty", False):      # some text or control repainted (a new value,
            self._dirty = False                 # hover, typing): the glow follows next tick
            self._bleed_at = 0.0
        if self.still:
            if self._bleed is not None or getattr(self, "_bloom", None) is not None:
                self._bleed = self._bloom = None
                self.update()
        elif now - self._bleed_at > self.BLEED_EVERY:
            self._bleed_at = now
            self._bleed = self._grab_bleed()
            self._flick = self._flicker(now - self._born)
            self._pending = True        # what repaints under the glass until our own paint
            self.update()               # is our doing, not a change of what's on screen               # the whole glass, a couple of times a second
            return
        # in between, only the strip the refresh band moves through
        from PySide6.QtCore import QRect
        y = self._band_y(now - self._born)
        band = QRect(0, round(y - 70), self.width(), 150)
        if band.intersects(self.rect()):
            self._pending = True
            self.update(band)

    def _watch(self):
        """Hear every repaint of what's on the display, so the bleed is never older than
        one tick (it used to lag up to a second: the old text glowed under the new one)."""
        parent = self.parentWidget()
        seen = getattr(self, "_watched", None)
        if seen is None:
            seen = self._watched = set()
        for w in parent.findChildren(QWidget):
            if w is self or id(w) in seen or any(w is k or k.isAncestorOf(w) for k in self.skip):
                continue
            seen.add(id(w))
            w.installEventFilter(self)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Paint and not self._grabbing and not getattr(self, "_pending", False):
            self._dirty = True
        return False

    def _layout_sig(self):
        parent = self.parentWidget()
        if parent is None:
            return None
        return tuple((id(c), c.isVisible(), c.geometry().getRect()) for c in parent.children()
                     if isinstance(c, QWidget) and c is not self)

    def _band_y(self, t: float) -> float:
        return (t % self.IDLE_BAND_S) / self.IDLE_BAND_S * (self.height() + 120) - 60

    @staticmethod
    def _flicker(t: float) -> int:
        import math
        return max(0, round(3 + 2 * math.sin(t * 7.3) + 1.5 * math.sin(t * 17.9)))

    def _grab_bleed(self) -> QPixmap | None:
        """What the display shows right now, turned into phosphor bleed: a soft glow plus a
        red ghost to the right and a blue one to the left, like light spilling on old glass."""
        parent = self.parentWidget()
        if parent is None:
            return None
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QRegion
        dpr = self.devicePixelRatioF()
        W, H = round(self.width() * dpr), round(self.height() * dpr)
        src = QPixmap(W, H)
        src.setDevicePixelRatio(dpr)
        src.fill(Qt.black)
        self._grabbing = True
        try:
            region = QRegion(self.geometry())
            for w in self.skip:     # a stale glow of a moving bar read as ghosting
                if w.isVisible():
                    region -= QRegion(w.geometry())
            parent.render(src, QPoint(), region, QWidget.DrawChildren)
        finally:
            self._grabbing = False
        w, h = self.width(), self.height()
        # bright pass: multiply the picture by itself twice, so the dark tube drops to ~black
        # and only text, outlines and lit pixels are left to bleed
        for _ in range(2):
            q = QPainter(src)
            q.setCompositionMode(QPainter.CompositionMode_Multiply)
            q.drawPixmap(0, 0, QPixmap(src))
            q.end()
        out = QPixmap(W, H)
        out.setDevicePixelRatio(dpr)
        out.fill(Qt.black)
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        # the beam sweeps sideways and the phosphor rises and falls on slow, sine-like flanks
        # (DEC CRT typography): light smears ALONG the scanline, far more than across it
        along = src.scaled(max(1, W // 7), H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        along = along.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        along.setDevicePixelRatio(dpr)
        p.setOpacity(0.30)
        p.drawPixmap(0, 0, along)
        # plus a faint round halo where a lot of phosphor is lit at once
        small = src.scaled(max(1, W // 5), max(1, H // 5), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        glow = small.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        glow.setDevicePixelRatio(dpr)
        p.setOpacity(0.18)
        p.drawPixmap(0, 0, glow)
        for dx, tint in ((1.5, QColor(255, 70, 90)), (-1.5, QColor(70, 150, 255))):
            ghost = QPixmap(src)
            q = QPainter(ghost)
            q.setCompositionMode(QPainter.CompositionMode_Multiply)
            q.fillRect(QRectF(0, 0, w, h), tint)
            q.end()
            p.setOpacity(0.20)
            p.drawPixmap(QPointF(dx, 0), ghost)
        p.end()
        # beam bloom: a bright spot is fatter than the scanline pitch, so lit text spills
        # into the dark gaps between scanlines (drawn above the glass, see paintEvent)
        bloom = QPixmap(W, H)
        bloom.setDevicePixelRatio(dpr)
        bloom.fill(Qt.black)
        q = QPainter(bloom)
        q.setCompositionMode(QPainter.CompositionMode_Plus)
        q.setOpacity(0.5)
        for dy in (-1.0, 1.0):
            q.drawPixmap(QPointF(0, dy), src)
        q.end()
        self._bloom = self._inside(bloom, dpr)
        return self._inside(out, dpr)

    def _inside(self, out: QPixmap, dpr: float) -> QPixmap:
        """Keep a layer inside the mouth and off the shell art."""
        clip = QPixmap(out.size())
        clip.setDevicePixelRatio(dpr)
        clip.fill(Qt.transparent)
        q = QPainter(clip)
        q.setRenderHint(QPainter.Antialiasing)
        q.setClipPath(self._path)
        q.drawPixmap(0, 0, out)
        self._under_art(q, dpr)
        q.end()
        return clip

    def _paint_idle(self, p: QPainter):
        import math
        import time
        if self._born is None:
            return
        t = time.monotonic() - self._born
        w, h = self.width(), self.height()
        if self._bleed is not None:
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Screen)
            p.drawPixmap(0, 0, self._bleed)
            p.restore()
        p.save()
        p.setClipPath(self._path)
        # slow refresh band rolling down the tube
        from PySide6.QtGui import QLinearGradient
        y = self._band_y(t)
        g = QLinearGradient(0, y - 60, 0, y + 60)
        g.setColorAt(0, QColor(220, 235, 255, 0))
        g.setColorAt(0.5, QColor(220, 235, 255, 16))
        g.setColorAt(1, QColor(220, 235, 255, 0))
        p.fillRect(QRectF(0, y - 60, w, 120), g)
        # a breath of flicker, a few levels at most (changes with each full refresh)
        p.fillRect(QRectF(0, 0, w, h), QColor(230, 240, 255, getattr(self, "_flick", 3)))
        p.restore()

    def _render(self, dpr: float) -> QPixmap:
        pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self._path)
        w, h = self.width(), self.height()
        if OLED:                        # true black: no glass, no scanlines, just a thin edge
            p.setClipping(False)
            edge = QColor(GLOW)
            edge.setAlpha(110)
            pen = p.pen()
            pen.setColor(edge)
            pen.setWidthF(1.5)
            p.setPen(pen)
            p.drawPath(self._path)
            self._under_art(p, dpr)
            p.end()
            return pm
        # aperture mask: faint red/green/blue phosphor columns
        for x in range(0, w, 3):
            for i, c in enumerate(((255, 40, 60, 10), (40, 255, 120, 10), (60, 120, 255, 8))):   # the pixel grid
                p.fillRect(QRectF(x + i, 0, 1, h), QColor(*c))
        # pixel grid: dark scanlines and dark columns, so the glass reads as little cells
        scan = QColor(0, 0, 0, 60)
        for y in range(0, h, 3):
            p.fillRect(QRectF(0, y + 2, w, 1), scan)

        # faded phosphor haze: washes out every colour on the glass a little
        haze = mix(QColor(T["fg"]), QColor("white"), 0.5)
        haze.setAlpha(6)
        p.fillRect(QRectF(0, 0, w, h), haze)
        # vignette: tube corners fall off into black
        g = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.62)
        g.setColorAt(0.0, QColor(0, 0, 0, 0))
        corner = QColor(T["bg"]).darker(200)
        corner.setAlpha(15)
        g.setColorAt(0.7, corner)
        corner.setAlpha(75)
        g.setColorAt(1.0, corner)
        p.fillRect(QRectF(0, 0, w, h), g)
        # curved glass reflection, upper left
        refl = QPainterPath()
        refl.addEllipse(QRectF(-w * 0.15, -h * 0.55, w * 0.9, h * 0.85))
        rg = QRadialGradient(QPointF(w * 0.25, h * 0.05), w * 0.55)
        rg.setColorAt(0, QColor(200, 230, 255, 24))
        rg.setColorAt(1, QColor(200, 230, 255, 0))
        p.fillPath(refl, rg)
        # inner tube edge glow
        p.setClipping(False)
        edge = QColor(GLOW)
        edge.setAlpha(80)
        pen = p.pen()
        pen.setColor(edge)
        pen.setWidthF(2.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(self._path)
        self._under_art(p, dpr)
        p.end()
        return pm

    def _under_art(self, p: QPainter, dpr: float):
        """Wipe the glass off wherever the shell art covers the display (a fringe tip that
        hangs over the edge, the soft inner shadow), so the art always reads on top."""
        side = round(SIZE * dpr)
        shell = kit_pixmap("shell").scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        shell.setDevicePixelRatio(dpr)
        p.setClipping(False)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        p.drawPixmap(-self.x(), -self.y(), shell)

    def paintEvent(self, _ev):
        dpr = self.devicePixelRatioF()
        self._pending = False
        if self._grabbing:              # being looked at for the bleed: show nothing
            return
        if self._cache is None or self._cache.devicePixelRatio() != dpr:
            self._cache = self._render(dpr)
        p = QPainter(self)
        if not OLED:
            self._paint_idle(p)
        p.drawPixmap(0, 0, self._cache)
        if not OLED and getattr(self, "_bloom", None) is not None:
            p.setOpacity(0.3)
            p.setCompositionMode(QPainter.CompositionMode_Screen)
            p.drawPixmap(0, 0, self._bloom)
        p.end()


class KitCanvas(QWidget):
    """Paints the shell; empty areas (hair, rim, chin) drag the window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(SIZE, SIZE)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._src = kit_pixmap("shell")
        self._cache: QPixmap | None = None
        self.video: QImage | None = None        # current preview frame or thumbnail
        self.title_font = None          # set by the window once the pixel font is loaded

    movie: QImage | None = None

    def set_movie(self, img: QImage | None):
        """Secret mode: a full, untinted picture filling the whole display (no title)."""
        self.movie = img
        self.update(SCREEN.boundingRect().toAlignedRect())

    def set_video(self, img: QImage | None):
        self.video = blue_tint(img) if img is not None and not img.isNull() else None
        self.update(SCREEN.boundingRect().toAlignedRect())
        for crt in self.findChildren(CRTOverlay):
            crt.refresh()               # the glow follows the new picture at once (no ghost)

    def shape_mask(self) -> QRegion:
        """Where the window has pixels: the shell plus the display it holds."""
        img = self._src.scaled(SIZE, SIZE, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).toImage()
        shell = QRegion(QBitmap.fromImage(img.createAlphaMask(Qt.ThresholdAlphaDither)))
        return shell.united(QRegion(SCREEN.toFillPolygon().toPolygon()))

    def _render_static(self, dpr: float) -> QPixmap:
        """Shell + lit tube + title, painted once (every repaint after that is one blit)."""
        side = round(SIZE * dpr)
        shell = self._src.scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        shell.setDevicePixelRatio(dpr)
        pm = QPixmap(side, side)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        box = SCREEN.boundingRect()
        p.save()
        p.setClipPath(SCREEN)
        tube = QRadialGradient(box.center(), box.width() * 0.62)       # lit tube, darker corners
        tube.setColorAt(0, QColor(CRT_CORE))
        tube.setColorAt(1, QColor(CRT_BG))
        p.fillRect(box, tube)
        p.restore()
        # the shell goes on top: its see-through mouth shows the tube, and its soft inner
        # shadow falls over the tube's edge
        p.drawPixmap(0, 0, shell)
        p.end()
        return pm

    def _paint_title(self, p: QPainter):
        if self.title_font is None:
            return
        dpr = self.devicePixelRatioF()
        if getattr(self, "_title_pm", None) is None or self._title_pm.devicePixelRatio() != dpr:
            self._title_pm = self._render_title(dpr)
        x, y, _w, _h = rect("title")
        p.save()
        p.setClipPath(SCREEN)                # the glow stays inside the display
        p.drawPixmap(QPointF(x - self.BANNER_PAD, y - self.BANNER_PAD), self._title_pm)
        p.restore()

    BANNER_PAD = 16

    def _render_title(self, dpr: float) -> QPixmap:
        """The title as a reverse-video banner: a lit phosphor bar with dark letters (CRT
        themes glow around it); OLED: a black bar outlined in cyan, cyan letters."""
        x, y, w, h = rect("title")
        pad = self.BANNER_PAD
        W, H = w + 2 * pad, h + 2 * pad
        f = pixel_font(self.title_font.family(), TITLE_BANNER_PX)
        f.setBold(False)
        f.setLetterSpacing(QFont.AbsoluteSpacing, TITLE_BANNER_SPACING)
        bar = QRectF(pad, pad, w, h)

        def layer(fill: QColor, k: int = 1) -> QPixmap:
            pm = QPixmap(round(W * dpr), round(H * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            q.setPen(Qt.NoPen)
            q.setBrush(fill)
            q.drawRoundedRect(bar, 2, 2)
            q.end()
            if k > 1:
                small = pm.scaled(max(1, pm.width() // k), max(1, pm.height() // k),
                                  Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                pm = small.scaled(pm.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
            return pm

        out = QPixmap(round(W * dpr), round(H * dpr))
        out.setDevicePixelRatio(dpr)
        out.fill(Qt.transparent)
        q = QPainter(out)
        q.setRenderHint(QPainter.Antialiasing)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        if T["crt"]:
            glow = QColor(T["ban_glow"])
            q.drawPixmap(0, 0, layer(glow, 10))          # wide halo
            q.drawPixmap(0, 0, layer(glow, 10))
            q.drawPixmap(0, 0, layer(glow, 4))           # close glow
            q.drawPixmap(0, 0, layer(QColor(T["ban"])))
            ink = QColor(T["ban_ink"])
        else:
            q.setPen(QPen(QColor(T["fg"]), 1.5))
            q.setBrush(QColor(T["ban"]))
            q.drawRoundedRect(bar.adjusted(0.75, 0.75, -0.75, -0.75), 2, 2)
            ink = QColor(T["ban_ink"])
        q.setFont(f)
        q.setPen(ink)
        # letter spacing adds room after the last letter too: shift by half of it to centre
        q.drawText(bar.translated(TITLE_BANNER_SPACING / 2, 1), Qt.AlignCenter, TITLE_TEXT)
        q.end()
        return out

    def paintEvent(self, ev):
        dpr = self.devicePixelRatioF()
        if self._cache is None or self._cache.devicePixelRatio() != dpr:
            self._cache = self._render_static(dpr)
        p = QPainter(self)
        r = ev.rect()
        p.drawPixmap(QRectF(r), self._cache, QRectF(r.x() * dpr, r.y() * dpr, r.width() * dpr, r.height() * dpr))
        if self.movie is not None:
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            box = SCREEN.boundingRect()
            p.save()
            p.setClipPath(SCREEN)
            p.fillRect(box, QColor(0, 0, 0))
            iw, ih = self.movie.width(), self.movie.height()
            k = max(box.width() / iw, box.height() / ih)                # fill the whole mouth
            tgt = QRectF(0, 0, iw * k, ih * k)
            tgt.moveCenter(box.center())
            p.drawImage(tgt, self.movie)
            p.restore()
            p.end()
            return
        if self.video is not None:
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            box = SCREEN.boundingRect()
            p.save()
            p.setClipPath(SCREEN)
            iw, ih = self.video.width(), self.video.height()
            k = max(box.width() / iw, box.height() / ih)                # cover the display
            tgt = QRectF(0, 0, iw * k, ih * k)
            tgt.moveCenter(box.center())
            p.setOpacity(1 - PREVIEW_DIM)
            p.drawImage(tgt, self.video)
            p.restore()
        self._paint_title(p)
        p.end()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            wh = self.window().windowHandle()
            if wh is not None:
                wh.startSystemMove()


# --------------------------------------------------------------------------- #
# Window
# --------------------------------------------------------------------------- #

def scale_css(css: str, k: float) -> str:
    """Every px size in a style sheet times k (font sizes no smaller than 12 px)."""
    import re

    def one(m):
        n = int(m.group(2))
        if m.group(1):
            return f"{m.group(1)}{max(12, round(n * k))}px"
        return f"{round(n * k)}px"
    return re.sub(r"(font-size:\s*)?(\d+)px", one, css)


def _rgba(c: str) -> str:
    q = QColor(c)
    return f"rgba({q.red()}, {q.green()}, {q.blue()}, {q.alpha()})"


def kit_css(mono: str) -> str:
    """The display and its popups as a terminal, in the current theme's palette."""
    fs = f"{FONT_PX}px"
    fg, dim, hi, line, hot = T["fg"], T["dim"], T["hi"], T["line"], T["hot"]
    box, bg, ok = _rgba(T["box"]), T["bg"], T["ok"]
    return f"""
    * {{ font-family: "{mono}", "{FALLBACK_FONT}"; color: {fg}; font-size: {fs}; font-weight: {"bold" if DOT_STRETCH else "normal"}; }}
    QToolTip {{ background: {T["panel"]}; color: {hi}; border: 1px solid {line}; font-size: 16px; }}
    QLineEdit {{
        background: {box}; border: 2px solid {line}; border-radius: 4px;
        padding: 0 7px; font-size: {fs}; color: {fg}; selection-background-color: {line};
        selection-color: {hi};
    }}
    QLineEdit:focus {{ border-color: {fg if T["crt"] else hot}; }}
    QLineEdit#url {{ color: {hi}; }}
    QLineEdit[error="true"] {{ border-color: {hot}; }}
    QComboBox QAbstractItemView {{
        background: {bg}; color: {fg}; border: 2px solid {line}; font-size: {fs};
        selection-background-color: {line}; selection-color: {hi}; outline: 0;
    }}
    QLabel#prefix, QLabel#saveLabel {{ color: {dim}; background: transparent; }}
    #download {{ font-size: {BIG_PX}px; }}
    QLabel#filename {{ color: {hi}; }}
    QLabel#stat {{ color: {dim}; }}
    QLabel#size, QLabel#speed {{ color: {dim}; font-size: {SMALL_PX}px; }}
    QLabel#percent {{ color: {hi}; font-size: {SMALL_PX}px; }}
    QPushButton#uninstall {{ background: transparent; border: 0; color: {dim}; font-size: {LINK_PX}px; }}
    QPushButton#uninstall:hover {{ color: {hi}; }}
    QLabel[state="idle"], QLabel#stat[state="idle"] {{ color: {dim}; }}
    QLabel[state="error"], QLabel#stat[state="error"] {{ color: {hot}; }}
    QLabel[state="done"], QLabel#stat[state="done"] {{ color: {ok}; }}
    QDialog {{ background: transparent; border: none; }}
    QDialog QLabel#head {{ color: {hi}; letter-spacing: 4px; }}
    QListWidget {{ background: {box}; border: 2px solid {line}; border-radius: 4px; padding: 4px; }}
    QListWidget::item:selected {{ background: {line}; color: {hi}; }}
    QDialog QPushButton, QFrame#welcome QPushButton {{
        color: {hi}; background: {box}; padding: 2px 14px; min-height: 26px;
        border: 2px solid {line}; border-radius: 4px;
    }}
    QDialog QPushButton:hover, QFrame#welcome QPushButton:hover {{ border-color: {fg if T["crt"] else hi}; }}
    QDialog QPushButton:default, QDialog QPushButton#ok, QFrame#welcome QPushButton {{ border-color: {hot}; }}
    QDialog QPushButton:disabled {{ color: {dim}; border-color: {line}; }}
    QSlider#size {{ min-height: 34px; }}
    QPushButton#apply {{ padding: 2px 16px; }}
    QSlider#size::groove:horizontal {{ height: 4px; background: {line}; border-radius: 2px; }}
    QSlider#size::sub-page:horizontal {{ background: {fg}; border-radius: 2px; }}
    QSlider#size::handle:horizontal {{
        width: 14px; margin: -7px 0; border-radius: 8px; border: 2px solid {hi}; background: {bg};
    }}
    QSlider#size::handle:horizontal:hover {{ border-color: {hot}; }}
    QLabel#sizeValue {{ color: {hi}; }}
    QLabel#hint {{ color: {dim}; font-size: 16px; }}
    QFrame#welcome QLabel {{ background: transparent; }}
    QFrame#welcome QLabel#head {{ color: {hi}; letter-spacing: 4px; }}
    """


class KitWindow(MainWindow):
    """The Very Rare design. Same engine and queue as every other skin."""

    theme_override: str | None = None       # tests: build with this theme

    def _build_ui(self):
        self._cards = []                      # cards shown on the display (thank-you, updated)
        set_theme(self.theme_override or saved_theme())
        self.theme = THEME
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        mono = load_pixel_font()
        self._mono = mono
        from .gui import app_size
        self._pop_k = 100 / app_size()       # popups grow back when the app is made smaller
        self.setStyleSheet(kit_css(mono))
        self._pixel = pixel_font(mono)

        canvas = KitCanvas(self)
        canvas.title_font = self._pixel
        self.canvas = canvas

        def place(widget, name):
            widget.setParent(canvas)
            widget.setGeometry(*rect(name))
            return widget

        def press(*_):
            sound.play("click")

        def pix(name, text, tip, slot, icon=""):
            b = place(PixelButton(text, tip, icon), name)
            b.setObjectName(name)
            if name != "download":           # DOWNLOAD plays the disc sound instead
                b.clicked.connect(press)
            b.clicked.connect(slot)
            return b

        def art(name, tip, slot, shape="pill"):
            b = place(ArtButton(name, tip, shape), name)
            b.clicked.connect(slot)
            return b

        # ---- shell buttons
        self.min_btn = art("minimize", "Minimize", self._minimize, "round")
        self.close_btn = art("close", "Close", self.close, "round")
        self.min_btn.pressed.connect(press)
        self.close_btn.pressed.connect(press)
        # the top side button (the kit's "queue" spot) shows the app info
        self.info_btn = place(ArtButton("info", "About", "round", art="info"), "queue")
        self.info_btn.clicked.connect(self._show_info)
        self.queue_btn = self.info_btn          # old name, kept for callers
        # the bottom side button keeps the kit's stats art but opens Settings
        self.stats_btn = art("stats", "Settings", self._show_settings, "round")
        self.settings_btn = self.stats_btn

        # ---- link + format
        self.url_edit = place(QLineEdit(), "url")
        self.url_edit.setObjectName("url")
        self.url_edit.setPlaceholderText("YouTube, X or Insta link")
        self.url_edit.setAccessibleName("Link")
        self.url_edit.returnPressed.connect(self._add_job)
        self.url_edit.textEdited.connect(self._clear_url_error)
        self.url_edit.textEdited.connect(self._check_secret)
        link = QLabel("LINK", self.url_edit)           # dim prefix inside the box
        link.setObjectName("prefix")
        link.setAttribute(Qt.WA_TransparentForMouseEvents)
        link.ensurePolished()                         # the style sheet's font, not the default
        lw = link.fontMetrics().horizontalAdvance("LINK ")
        link.setGeometry(9, 0, lw, rect("url")[3])
        link.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.url_edit.setTextMargins(lw + 2, 0, 0, 0)
        self.link_prefix = link
        self.paste_btn = pix("paste", "PASTE", "Paste the link from the clipboard", self._paste)

        self.format_combo = place(KitCombo(), "format")
        self.format_combo.prefix = "FORMAT"
        self.format_combo.addItems(list(FORMATS.keys()))
        self.format_combo.setAccessibleName("Format")
        self.quality_combo = place(KitCombo(), "quality")
        self.quality_combo.prefix = "QUALITY"
        self.quality_combo.setAccessibleName("Quality")
        self.download_btn = pix("download", "DOWNLOAD", "Download", self._add_job)
        self.download_btn.pinkable = True

        # ---- destination
        self.save_label = place(QLabel("SAVE"), "saveLabel")
        self.save_label.setObjectName("saveLabel")
        self.save_label.hide()          # SAVE now sits inside the box, like LINK
        self.out_edit = place(QLineEdit(), "destination")
        self.out_edit.setAccessibleName("Save to")
        save = QLabel("SAVE", self.out_edit)
        save.setObjectName("prefix")
        save.setAttribute(Qt.WA_TransparentForMouseEvents)
        save.ensurePolished()
        sw = save.fontMetrics().horizontalAdvance("SAVE ")
        save.setGeometry(9, 0, sw, rect("destination")[3])
        save.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.out_edit.setTextMargins(sw + 2, 0, 0, 0)
        self.save_prefix = save
        self.browse_btn = pix("browse", "...", "Choose folder", self._browse)

        # ---- status
        # the job's file name on the left, the status (eating, COMPLETED !) on the right;
        # with no job, the status alone takes the whole line
        self.title_label = place(QLabel(), "filename")
        self.title_label.setObjectName("filename")
        self.title_label.hide()
        self.name_label = place(QLabel(), "filename")
        self.name_label.setObjectName("stat")
        self.percent_label = place(QLabel(), "percent")
        self.percent_label.setObjectName("percent")
        self.percent_label.setAlignment(Qt.AlignCenter)
        self.bar = place(SegmentBar(), "progress")
        self.title_label.raise_()           # the status text sits inside the bar
        self.name_label.raise_()
        self.size_label = place(QLabel(), "size")
        self.size_label.setObjectName("size")
        self.size_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.speed_label = place(QLabel(), "speed")
        self.speed_label.setObjectName("speed")
        self.speed_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        # ---- actions
        self.cancel_btn = pix("cancel", "CANCEL", "Cancel the download", self._cancel)
        self.cancel_btn.setEnabled(False)
        self.open_btn = pix("openFolder", "OPEN FOLDER", "Open the download folder", self._open_folder)
        self.update_btn = place(QPushButton("Update"), "update")
        self.update_btn.setObjectName("uninstall")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.setToolTip("Get the newest version from GitHub")
        self.update_btn.clicked.connect(press)
        self.update_btn.clicked.connect(self._check_update)
        self.uninstall_btn = place(QPushButton("Uninstall"), "uninstall")
        self.uninstall_btn.setObjectName("uninstall")
        self.uninstall_btn.setCursor(Qt.PointingHandCursor)
        self.uninstall_btn.setToolTip("Delete this app from your computer (downloads are kept)")
        self.uninstall_btn.clicked.connect(self._uninstall)

        # ---- engine options with no place in the design: defaults, kept hidden
        hidden = QWidget(canvas)
        hidden.hide()
        self.quality_label = QLabel(hidden)
        self.gif_fps = QComboBox(hidden)
        self.gif_fps.addItems(GIF_FPS)
        self.gif_fps.setCurrentText("15 fps")
        self.gif_start = QDoubleSpinBox(hidden)
        self.gif_start.setRange(0, 36000)
        self.gif_dur = QDoubleSpinBox(hidden)
        self.gif_dur.setRange(0, 600)
        self.gif_dur.setValue(10)
        self.gif_dur.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.gif_box = QWidget(hidden)
        self.gif_label = QLabel(hidden)
        self.cookies_combo = QComboBox(hidden)
        self.cookies_combo.addItems(BROWSERS)
        self.meta_check = QCheckBox(hidden)
        self.meta_check.setChecked(True)
        self.clear_btn = QPushButton(hidden)
        self.clear_btn.clicked.connect(self._clear_finished)
        self.table = QTableWidget(0, 4, hidden)     # the queue model behind the queue popup
        self.log_view = QPlainTextEdit(hidden)
        self.log_view.setMaximumBlockCount(2000)
        self.footer = QLabel(hidden)

        # ---- live preview of the link, playing in the display behind the controls
        from .preview import Previewer
        box = SCREEN.boundingRect()
        self._frame_lock = threading.Lock()
        self._next_frame: tuple | None = None
        self.previewer = Previewer(round(box.width()), round(box.height()),
                                   on_frame=self._post_frame, on_thumb=self._post_thumb)
        self._frame_timer = QTimer(self)
        self._frame_timer.timeout.connect(self._show_frame)    # runs only while a thumbnail is due

        for w in canvas.findChildren(QWidget):          # crisp bitmap glyphs everywhere in the display
            if w.parent() is canvas and not isinstance(w, ArtButton):
                f = w.font()
                f.setStyleStrategy(self._pixel.styleStrategy())
                w.setFont(f)
        self.crt = CRTOverlay(canvas)
        self.crt.skip = [self.bar]
        self.crt.raise_()
        # secret movie: a small close cross in the display's top-left corner
        self._secret_x = place(PixelButton("", "Stop the video (Esc)", icon="x"), "secretClose")
        self._secret_x.setObjectName("secretClose")
        self._secret_x.clicked.connect(self._secret_stop)
        self._secret_x.hide()
        self._secret_vol = place(VolumeControl(float(self.settings.value("secret/volume", 1.0))),
                                 "secretVolume")
        self._secret_vol.changed.connect(self._set_secret_volume)
        self._secret_vol.hide()
        self._movie_timer = QTimer(self)
        self._movie_timer.setTimerType(Qt.PreciseTimer)
        self._movie_timer.timeout.connect(self._show_movie_frame)

        self.setCentralWidget(canvas)
        self.setFixedSize(SIZE, SIZE)
        # no setMask: a mask is 1-bit and gives jagged edges; the translucent window's own
        # alpha already shapes it (and lets clicks through outside the head)
        self.setTabOrder(self.url_edit, self.paste_btn)
        # keyboard order follows the screen: link, format, quality, folder, then DOWNLOAD
        for a, b in ((self.paste_btn, self.format_combo), (self.format_combo, self.quality_combo),
                     (self.quality_combo, self.out_edit), (self.out_edit, self.download_btn)):
            self.setTabOrder(a, b)
        self._title = ""
        self._running_url = None
        self._previewing = False
        self._failed = 0
        self._set_status("Ready", state="idle")

        self.format_combo.currentTextChanged.connect(self._on_format_changed)
        self._on_format_changed(self.format_combo.currentText())

    # ---- event pump: idle when nothing runs; progress collapsed to the latest -------
    def _drain_events(self):
        import queue as _q
        batch = []
        for _ in range(500):
            try:
                batch.append(self.worker.events.get_nowait())
            except _q.Empty:
                break
        last_progress = {}
        for i, (name, args) in enumerate(batch):
            if name == "progress":
                last_progress[args[0]] = i
        for i, (name, args) in enumerate(batch):
            if name == "progress" and last_progress.get(args[0]) != i:
                continue                      # an older progress tick: skip, a newer one follows
            self._handlers[name](*args)
        if not self.busy and not self.queue and self.worker.events.empty():
            self._pump_timer.stop()

    # ---- link preview -----------------------------------------------------
    def _start_preview(self, url: str):
        """Show the thumbnail of the link being downloaded in the display (black again when it ends)."""
        with self._frame_lock:
            self._next_frame = ("clear",)
        self._previewing = True
        self._frame_timer.start(100)
        self.previewer.start(url)

    def _stop_preview(self):
        self.previewer.stop()
        self._previewing = False
        with self._frame_lock:
            self._next_frame = ("clear",)
        self._frame_timer.start(100)

    def _post_frame(self, w: int, h: int, data: bytes):       # preview thread
        with self._frame_lock:
            self._next_frame = ("rgb", w, h, data)

    def _post_thumb(self, data: bytes):                         # preview thread
        with self._frame_lock:
            if self._next_frame is None or self._next_frame[0] == "clear":
                self._next_frame = ("thumb", data)

    def _show_frame(self):
        with self._frame_lock:
            item, self._next_frame = self._next_frame, None
        if item is None:
            return
        if item[0] == "clear":
            self.canvas.set_video(None)
            if not self._previewing:
                self._frame_timer.stop()
            return
        self._frame_timer.stop()            # one still per download
        if item[0] == "thumb":
            img = QImage.fromData(item[1])
            if not img.isNull():
                self.canvas.set_video(img)
        else:
            _k, w, h, data = item
            self.canvas.set_video(QImage(data, w, h, w * 3, QImage.Format_RGB888).copy())

    # ---- status area ------------------------------------------------------
    def _set_status(self, name: str, percent: str = "", size: str = "", speed: str = "",
                    state: str = "", tip: str | None = None):
        more = len(self.queue)
        if more and state not in ("idle",):
            size = size or f"+{more} waiting"
        lab, tl = self.name_label, self.title_label
        job = self._job_name() if state in ("", "done") else ""
        x, y, w, h = rect("filename")
        sx, _sy, sw, _sh = rect("stat")
        running = name == EATING        # a download runs: no text, just the bar filling
        if hasattr(self, "bar"):
            self.bar.faded = not running and bool(name)
            self.bar.update()
        if running:
            lab.hide()
            tl.hide()
            shown = ""
        elif job:                        # file name left, status right
            lab.show()
            shown = name
            lab.setGeometry(sx, y, sw, h)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lab_w = min(sw, lab.fontMetrics().horizontalAdvance(shown) + 6)
            tl.setGeometry(x, y, sx + sw - x - lab_w - 12, h)
            tl.setText(tl.fontMetrics().elidedText(job, Qt.ElideMiddle, tl.width() - 4))
            tl.setToolTip(job)
            tl.show()
        else:                            # the status alone, across the line
            lab.show()
            shown = name
            lab.setGeometry(x, y, sx + sw - x, h)
            lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            tl.hide()
        lab.setProperty("state", state)
        lab.setText(lab.fontMetrics().elidedText(shown, Qt.ElideMiddle, lab.width() - 4))
        lab.setToolTip(tip if tip is not None else name)
        if hasattr(self, "bar"):
            self.bar.setToolTip(" ".join(t for t in (job, percent, size, speed) if t) if running else "")
        lab.style().unpolish(lab)
        lab.style().polish(lab)
        if hasattr(self, "crt") and getattr(self, "_last_status", None) != (name, state):
            self._last_status = (name, state)
            self.crt.refresh()          # a new message: the bleed follows at once (no ghost)
        self.percent_label.setText(percent)
        self.size_label.setText(size)
        self.speed_label.setText(speed)
        for extra in (self.percent_label, self.size_label, self.speed_label):
            extra.hide()                 # no room under the bar any more (tooltip has it)

    def _job_name(self) -> str:
        """The file being downloaded (or just downloaded), for the left of the status line."""
        return getattr(self, "_job_file", "") or getattr(self, "_title", "")

    def _url_error(self, msg: str):
        self.url_edit.setProperty("error", True)
        self.url_edit.style().unpolish(self.url_edit)
        self.url_edit.style().polish(self.url_edit)
        self._set_status(msg, state="error")
        self.url_edit.setFocus()

    @Slot()
    def _clear_url_error(self, *_):
        if self.url_edit.property("error"):
            self.url_edit.setProperty("error", False)
            self.url_edit.style().unpolish(self.url_edit)
            self.url_edit.style().polish(self.url_edit)
            if not self.busy:
                self._set_status("Ready", state="idle")

    # ---- overrides --------------------------------------------------------
    def _on_format_changed(self, text: str):
        super()._on_format_changed(text)
        self.gif_box.hide()
        self.gif_label.hide()

    def _add_job(self):
        urls = self.url_edit.text().split()
        if not urls:
            return self._url_error("Paste a link first")
        bad = [u for u in urls if not u.lower().startswith(("http://", "https://"))]
        if bad:
            return self._url_error("Not a web link (http/https)")
        active = {job.url for _row, job in self.queue}
        if self.busy and self._running_url:
            active.add(self._running_url)
        if any(u in active for u in urls):
            return self._url_error("Already downloading that")
        self._clear_url_error()
        sound.play("download")                # disc sound (50% volume, fades out)
        self.download_btn.hold_pink()   # pink while it works, fades back to blue at the end
        super()._add_job()

    def _pump(self):
        was_busy = self.busy
        nxt = self.queue[0][1].url if self.queue and not self.busy else None
        super()._pump()
        if self.busy and not self._pump_timer.isActive():
            self._pump_timer.start(50)
        if self.busy and not was_busy:
            self._running_url = nxt
            self._start_preview(nxt)
            self._title = ""
            self._job_file = ""
            self.bar.setValue(None)
            self._set_status(EATING, state="")

    @Slot(int, float, str)
    def _on_progress(self, row, pct, text):
        super()._on_progress(row, pct, text)
        parts = [t.strip() for t in text.split("·")]
        size = next((t for t in parts if " / " in t), "")
        speed = next((t for t in parts if t.endswith("/s")), "")
        if not size and not speed:      # Fetching info… / Converting… / Making GIF…
            size = text
        self.bar.setValue(None if pct < 0 else pct)
        self._set_status(EATING, "" if pct < 0 else f"{int(pct)}%",
                         size, speed, tip=f"{self._title}\n{text}".strip())

    @Slot(int, str)
    def _on_title(self, row, title):
        super()._on_title(row, title)
        self._title = title

    @Slot(int, bool, str)
    def _on_finished(self, row, ok, info):
        if ok:
            self.bar.setValue(100)
            try:
                import stat
                os.chmod(info, os.stat(info).st_mode | stat.S_IWRITE)   # never leave it read-only
                nbytes = os.path.getsize(info)
            except OSError:
                nbytes = 0
            self._bump_stats(nbytes)
            self._job_file = os.path.basename(info) if info else ""
            self._set_status(DONE, state="done", tip=info)
            sound.play("complete")          # finished chime (50% volume)
        elif info == "Cancelled":
            self.bar.setValue(0)
            self._set_status("Cancelled", state="idle")
        else:
            self._failed += 1
            self.bar.setValue(0)
            self._set_status(info.splitlines()[0] if info else "Download failed", state="error", tip=info)
        self._title = ""
        self._job_file = ""
        self._running_url = None
        self._stop_preview()            # back to a black display (the next job restarts it)
        super()._on_finished(row, ok, info)
        if not self.busy and not self.queue:
            self.download_btn.release_pink()

    def _cancel(self):
        super()._cancel()
        if self.worker.current:
            self._set_status("Cancelling…", state="idle")

    def _open_folder(self):
        last = self.results.get(max(self.results)) if self.results else None
        if last and os.path.exists(last):
            self._reveal(last)
        else:
            path = self.out_edit.text().strip()
            if path and not os.path.isdir(path):
                self._set_status("Folder doesn't exist", state="error")
                return
            self._open_path(path)

    def closeEvent(self, ev):
        if getattr(self, "_goodbye", None) is not None:      # animation already running
            ev.ignore()
            return
        if not getattr(self, "_goodbye_done", False):
            if (self.busy and not getattr(self, "_uninstalling", False)
                    and not getattr(self, "_skip_close_confirm", False)):
                if not self._confirm("Still downloading", "Stop it and close?", "STOP + CLOSE", "KEEP"):
                    ev.ignore()
                    return
            from PySide6.QtGui import QGuiApplication
            if (self.isVisible() and not getattr(self, "_skip_close_confirm", False)
                    and QGuiApplication.platformName() != "offscreen"):
                ev.ignore()
                self._goodbye = Goodbye(self, self._finish_close)  # shrink, bounce, gone
                return
        self.previewer.stop()
        self._frame_timer.stop()
        super().closeEvent(ev)

    # ---- secret: type SATURN in the link field ---------------------------------
    SECRET_WORD = "SATURN"
    _secret = False

    def _check_secret(self, text: str):
        if text.strip().upper() == self.SECRET_WORD and not self._secret and not self.busy:
            QTimer.singleShot(0, self._secret_start)

    def _screen_widgets(self):
        box = SCREEN.boundingRect().toRect()
        skip = (self.crt, self.min_btn, self.close_btn, self.queue_btn, self.stats_btn)
        return [c for c in self.canvas.children()
                if isinstance(c, QWidget) and c.isVisible() and c not in skip
                and not isinstance(c, CRTPowerOn) and box.intersects(c.geometry())]

    def _switch_screen(self, change):
        """CRT switches off, `change()` swaps what's on the display, CRT switches on."""
        def dark():
            change()
            on = CRTPowerOn(self.canvas)
            on.start()
            off.hide()
            off.deleteLater()
            if self._secret_x.isVisible():
                self._secret_x.raise_()
                self._secret_vol.raise_()
        off = CRTPowerOn(self.canvas, reverse=True, done=dark)
        off.start()

    def _secret_start(self):
        from .secret import MoviePlayer, movie_path
        if not os.path.isfile(movie_path()):
            return
        self._secret = True
        self.url_edit.clear()
        self._clear_url_error()

        def show_movie():
            self._secret_hidden = self._screen_widgets()
            for wdg in self._secret_hidden:
                wdg.hide()
            black = QImage(4, 3, QImage.Format_RGB888)
            black.fill(QColor(0, 0, 0))
            self.canvas.set_movie(black)
            self._movie_ended = False
            self._movie_frame = None
            self.crt.still = True
            self.crt._bleed = self.crt._bloom = None
            self._secret_x.show()
            self._secret_x.raise_()
            self._secret_vol.show()
            self._secret_vol.raise_()
            box = SCREEN.boundingRect()
            self._player = MoviePlayer(movie_path(), self._post_movie_frame, self._post_movie_end,
                                       max_w=round(box.width() * 1.5), volume=self._secret_vol.value)
            self._player.start()
            self._movie_timer.start(15)
        self._switch_screen(show_movie)

    def _set_secret_volume(self, v: float):
        self.settings.setValue("secret/volume", v)
        if getattr(self, "_player", None):
            self._player.set_volume(v)

    def _post_movie_frame(self, w: int, h: int, data: bytes):     # player thread
        self._movie_frame = (w, h, data)

    def _post_movie_end(self):                                     # player thread
        self._movie_ended = True

    def _show_movie_frame(self):
        f, self._movie_frame = getattr(self, "_movie_frame", None), None
        if f is not None and self._secret:
            w, h, data = f
            self.canvas.set_movie(QImage(data, w, h, w * 3, QImage.Format_RGB888).copy())
        if getattr(self, "_movie_ended", False):
            self._movie_ended = False
            self._secret_stop()

    def _secret_stop(self):
        if not self._secret:
            return
        self._secret = False
        self._movie_timer.stop()
        if getattr(self, "_player", None):
            self._player.stop()
            self._player = None
        self._secret_x.hide()
        self._secret_vol.hide()

        def back():
            self.canvas.set_movie(None)
            self.crt.still = False
            self.crt._bleed = self.crt._bloom = None
            self.crt.refresh()
            for wdg in getattr(self, "_secret_hidden", []):
                wdg.show()
            self._secret_hidden = []
        self._switch_screen(back)

    def keyPressEvent(self, ev):
        if self._secret and ev.key() == Qt.Key_Escape:
            return self._secret_stop()
        super().keyPressEvent(ev)

    def _finish_close(self):
        self._goodbye = None
        self._goodbye_done = True
        self.close()

    # ---- update -----------------------------------------------------------
    def _run_bg(self, fn, done):
        """Run fn() on a thread; call done(result, error) back on the GUI thread."""
        import queue as _q
        import threading
        box: _q.Queue = _q.Queue()

        def work():
            try:
                box.put((fn(), None))
            except Exception as e:  # noqa: BLE001
                box.put((None, e))

        def poll():
            try:
                res, err = box.get_nowait()
            except _q.Empty:
                return
            timer.stop()
            timer.deleteLater()
            done(res, err)

        timer = QTimer(self)
        timer.timeout.connect(poll)
        timer.start(80)
        threading.Thread(target=work, daemon=True).start()

    def _check_update(self):
        from . import updater
        if self.busy or self.queue:
            return self._set_status("Finish the downloads first", state="error")
        self.update_btn.setEnabled(False)
        self._set_status("Checking for updates", state="idle")
        self._run_bg(updater.check, self._on_update_checked)

    def _on_update_checked(self, info, err):
        from .updater import current_label as updater_label
        self.update_btn.setEnabled(True)
        if err:
            return self._set_status(str(err), state="error")
        if not info:
            return self._set_status(f"Up to date ({updater_label()})", state="idle")
        d, lay = self._popup("Update")
        msg = QLabel(f"A new version is out\n({info['label']}, you have {updater_label()})")
        msg.setAlignment(Qt.AlignCenter)
        lay.addWidget(msg)
        row = QHBoxLayout()
        later = QPushButton("Later")
        later.clicked.connect(d.reject)
        go = QPushButton("Update")
        go.clicked.connect(d.accept)
        row.addWidget(later)
        row.addStretch(1)
        row.addWidget(go)
        lay.addLayout(row)
        d.resize(round(300 * self._pop_k), round(10 * self._pop_k))
        d.move(self.geometry().center() - d.rect().center())
        if d.exec() == QDialog.Accepted:
            self._download_update(info)

    def _download_update(self, info):
        from . import updater
        self.update_btn.setEnabled(False)
        self.download_btn.setEnabled(False)
        self._set_status(f"Getting {info['label']}", state="")
        self.bar.setValue(0)
        prog = {"done": 0, "total": 0}

        def tick():
            if prog["total"]:
                pct = 100 * prog["done"] / prog["total"]
                self.bar.setValue(pct)
                self.percent_label.setText(f"{pct:.0f}%")
            self.size_label.setText(f"{prog['done'] / 1e6:.1f} MB")

        ticker = QTimer(self)
        ticker.timeout.connect(tick)
        ticker.start(150)

        def fetch():
            return updater.download(info, lambda d, t: prog.update(done=d, total=t))

        def fetched(new_root, err):
            ticker.stop()
            ticker.deleteLater()
            if err:
                self.update_btn.setEnabled(True)
                self.download_btn.setEnabled(True)
                self.bar.setValue(0)
                return self._set_status(str(err), state="error")
            # remember what we're updating from: the new version greets the user on its
            # first start (disc sound + "UPDATED !")
            self.settings.setValue("update/from", updater.current_label())
            self.settings.sync()
            try:
                updater.apply(new_root)
            except Exception as e:  # noqa: BLE001
                self.update_btn.setEnabled(True)
                self.download_btn.setEnabled(True)
                return self._set_status(str(e).splitlines()[0], state="error")
            self._set_status("Updated! Restarting", state="idle")
            self._uninstalling = True          # no settings save / close questions
            QTimer.singleShot(400, self.close)
            # the swap script waits for this process: make sure it really ends
            QTimer.singleShot(2500, lambda: os._exit(0))

        self._run_bg(fetch, fetched)

    # ---- stats ------------------------------------------------------------
    def _bump_stats(self, nbytes: int):
        s = self.settings
        s.setValue("stats/count", int(s.value("stats/count", 0)) + 1)
        s.setValue("stats/bytes", int(s.value("stats/bytes", 0)) + nbytes)

    def _popup(self, title: str) -> tuple[QDialog, QVBoxLayout]:
        # a popup window: a click anywhere outside closes it (same as Close / OK)
        d = KitPopup(self)
        d.setFont(self._pixel)
        if self._pop_k != 1:              # smaller app: bigger popups, still easy to read
            d.setStyleSheet(scale_css(kit_css(self._mono), self._pop_k))
        d.setWindowTitle(title)
        lay = QVBoxLayout(d)
        k = self._pop_k
        lay.setContentsMargins(round(12 * k), round(8 * k), round(12 * k), round(10 * k))
        lay.setSpacing(round(6 * k))
        head = QLabel(title.upper())
        head.setObjectName("head")
        head.setAlignment(Qt.AlignCenter)
        lay.addWidget(head)
        return d, lay

    def _uninstall(self):
        sound.play("click")                    # it opens a question: one click sound, not two
        super()._uninstall()
        if not getattr(self, "_uninstalling", False):
            sound.play("click")

    def _confirm(self, title: str, text: str, yes: str, no: str) -> bool:
        """A yes/no question in the app's own popup style (a click outside = no)."""
        d, lay = self._popup(title)
        msg = QLabel(text)
        msg.setAlignment(Qt.AlignCenter)
        lay.addWidget(msg)
        row = QHBoxLayout()
        b_no, b_yes = QPushButton(no), QPushButton(yes)
        b_no.clicked.connect(d.reject)
        b_yes.clicked.connect(d.accept)
        row.addWidget(b_no)
        row.addWidget(b_yes)
        lay.addLayout(row)
        d.setMinimumWidth(round(380 * self._pop_k))
        d.adjustSize()
        d.move(self.mapToGlobal(self.rect().center()) - d.rect().center())
        b_no.setFocus()
        return d.exec() == QDialog.Accepted

    def _show_queue(self):
        d, lay = self._popup("Queue")
        lst = QListWidget()
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lst.setTextElideMode(Qt.ElideMiddle)
        lst.setSpacing(2)
        for r in range(self.table.rowCount()):
            t, f, st = (self.table.item(r, c) for c in (COL_TITLE, COL_FORMAT, COL_STATUS))
            it = QListWidgetItem(f"{t.text()}\n   {f.text()}  ·  {st.text()}")
            it.setToolTip(t.toolTip() or t.text())
            it.setData(Qt.UserRole, r)
            lst.addItem(it)
        if not lst.count():
            lst.addItem("Nothing yet")
        lst.itemDoubleClicked.connect(lambda it: self._on_row_double_clicked(it.data(Qt.UserRole) or 0, 0))
        lst.setToolTip("Double-click a finished download to show the file")
        lay.addWidget(lst)
        row = QHBoxLayout()
        clear = QPushButton("Clear")
        clear.setEnabled(not (self.busy or self.queue) and self.table.rowCount() > 0)
        clear.clicked.connect(lambda: (self._clear_finished(), d.accept()))
        close = QPushButton("Close")
        close.clicked.connect(d.accept)
        row.addWidget(clear)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        d.resize(round(380 * self._pop_k), round(210 * self._pop_k))
        d.move(self.geometry().center() - d.rect().center())
        d.exec()

    def greet_after_update(self) -> bool:
        """First start after an in-app update: the disc sound and a green "UPDATED !"."""
        from .updater import current_label
        before = self.settings.value("update/from", "")
        if not before:
            return False
        self.settings.remove("update/from")
        self.settings.sync()
        if before == current_label():          # the update didn't take: stay quiet
            return False
        sound.play("download")
        self._set_status(f"UPDATED ! {current_label()}", state="done")
        # a card on the display; the person's size, theme and folder are kept as they were
        self.updated_card = self._crt_card(
            (("UPDATED !", "done"), (current_label(), ""), ("THANK YOU", "head"),
             ("for updating", "")), "START DOWNLOADING")
        return True

    REPO_URL = "https://github.com/1600miai-cmyk/very-rare-grabber"

    def _show_info(self):
        from . import __build__, __version__
        d, lay = self._popup("Info")
        s = self.settings
        count = int(s.value("stats/count", 0))
        ver = f"v{__version__}" + (f" build {__build__}" if __build__ else "")
        link = QLabel(f'<a href="{self.REPO_URL}" style="color:{PHOS_HI}; text-decoration:underline;">{ver}</a>')
        link.setObjectName("infoVersion")
        link.setTextFormat(Qt.RichText)
        link.setOpenExternalLinks(True)
        link.setToolTip(self.REPO_URL)
        link.setCursor(Qt.PointingHandCursor)
        link.setAlignment(Qt.AlignCenter)
        lay.addWidget(link)
        for text in ("MADE BY VERY RARE", "2027"):
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignCenter)
            lay.addWidget(lab)
        lay.addSpacing(4)
        for k, v in (("Media downloaded", str(count)),
                     ("Total size", human_size(int(s.value("stats/bytes", 0))))):
            r = QHBoxLayout()
            r.setSpacing(12)
            a, b = QLabel(k), QLabel(v)
            a.setStyleSheet(f"color: {PHOS_DIM};")
            r.addWidget(a)
            r.addStretch(1)
            r.addWidget(b)
            lay.addLayout(r)
        # how many computers have the app right now: asked again every time Info opens
        from . import users
        r = QHBoxLayout()
        r.setSpacing(12)
        a, active = QLabel("ACTIVE USERS"), QLabel("…")
        a.setStyleSheet(f"color: {PHOS_DIM};")
        active.setObjectName("activeUsers")
        r.addWidget(a)
        r.addStretch(1)
        r.addWidget(active)
        lay.addLayout(r)

        def got(n, _err):
            try:
                active.setText(f"{n:,}".replace(",", " ") if isinstance(n, int) else "…")
            except RuntimeError:        # Info already closed
                pass
        if users.enabled():
            self._run_bg(users.hello, got)
        close = QPushButton("Close")
        close.clicked.connect(d.accept)
        lay.addWidget(close, alignment=Qt.AlignRight)
        d.resize(round(320 * self._pop_k), round(10 * self._pop_k))
        d.move(self.geometry().center() - d.rect().center())
        d.exec()

    # ---- settings (the bottom side button) ------------------------------------
    THEMES = tuple(THEME_DIRS)

    def _show_settings(self):
        from .gui import SIZES, app_size
        d, lay = self._popup("Settings")
        k = self._pop_k
        s = self.settings
        start = app_size()
        row = QHBoxLayout()
        cap = QLabel("Size")
        cap.setStyleSheet(f"color: {PHOS_DIM};")
        value = QLabel(f"{start}%")
        value.setObjectName("sizeValue")
        row.addWidget(cap)
        row.addStretch(1)
        row.addWidget(value)
        lay.addLayout(row)
        slider = NotchSlider(Qt.Horizontal)
        slider.HANDLE = round(NotchSlider.HANDLE * k)
        slider.setObjectName("size")
        slider.setRange(0, len(SIZES) - 1)        # one notch per step
        slider.setPageStep(1)
        slider.setSingleStep(1)
        slider.setTickPosition(QSlider.TicksBelow)
        slider.setTickInterval(1)
        slider.setValue(SIZES.index(start))
        slider.setAccessibleName("App size")
        lay.addWidget(slider)
        ends = QHBoxLayout()
        for text in (f"{SIZES[0]}%", f"{SIZES[-1]}%"):
            lab = QLabel(text)
            lab.setObjectName("hint")
            ends.addWidget(lab)
            if text != f"{SIZES[-1]}%":
                ends.addStretch(1)
        lay.addLayout(ends)
        note = QLabel("")
        note.setObjectName("hint")
        note.hide()                             # only shown when it has something to say
        lay.addWidget(note)
        apply_btn = QPushButton("APPLY")
        apply_btn.setObjectName("apply")
        apply_btn.setEnabled(False)

        def moved(*_):
            value.setText(f"{SIZES[slider.value()]}%")
            apply_btn.setEnabled(SIZES[slider.value()] != start or theme.currentText() != self.theme)
        slider.valueChanged.connect(moved)
        lay.addSpacing(round(6 * k))
        trow = QHBoxLayout()
        tcap = QLabel("Theme")
        tcap.setStyleSheet(f"color: {PHOS_DIM};")
        theme = KitCombo()
        theme.setObjectName("theme")
        theme.setAccessibleName("Theme")
        theme.addItems(list(self.THEMES))
        theme.setCurrentIndex(self.THEMES.index(self.theme))
        theme.setMinimumWidth(round(170 * k))
        theme.currentIndexChanged.connect(moved)
        trow.addWidget(tcap)
        trow.addStretch(1)
        trow.addWidget(theme)
        lay.addLayout(trow)
        lay.addSpacing(round(4 * k))
        close = QPushButton("OK")
        close.clicked.connect(d.accept)
        buttons = QHBoxLayout()                 # APPLY sits right next to OK
        buttons.addStretch(1)
        buttons.addWidget(apply_btn)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        d.resize(round(340 * k), 10)
        d.move(self.geometry().center() - d.rect().center())
        self._settings_dialog = (d, slider, theme)
        self._settings_apply = apply_btn
        state = {"reopen": False}

        def apply():
            if self.busy:                          # never restart in the middle of a download
                s.setValue("ui/size", SIZES[slider.value()])
                s.setValue("ui/theme", theme.currentText())
                s.sync()
                note.setText("at next start")
                note.show()
                apply_btn.setEnabled(False)
                return
            state["reopen"] = True                 # the new size opens with Settings still up
            d.accept()
        apply_btn.clicked.connect(apply)
        d.finished.connect(lambda _r: self._apply_settings(SIZES[slider.value()], theme.currentText(),
                                                           reopen=state["reopen"]))
        if QApplication.platformName() == "offscreen" and getattr(self, "_settings_nonmodal", False):
            d.show()                      # tests drive it without blocking
        else:
            d.exec()

    def _apply_settings(self, size: int, theme: str, reopen: bool = False):
        from .gui import app_size
        s = self.settings
        s.setValue("ui/theme", theme)
        before = app_size()
        s.setValue("ui/size", size)
        s.sync()
        if size == before and theme == self.theme and not reopen:
            return
        if self.busy:
            self._set_status("New look at next start", state="idle")
            return
        self._relaunch(reopen)

    def _relaunch(self, reopen: bool = False):
        """Start a fresh copy at the new size where this one is. This one stays on screen
        until the new one is up, then goes away at once: it looks like a resize."""
        import subprocess
        import sys
        import uuid
        from .gui import relaunch_command
        c = self.geometry().center()
        r = self.devicePixelRatioF()
        token = uuid.uuid4().hex
        self.settings.setValue("ui/center", f"{round(c.x() * r)},{round(c.y() * r)}")  # device px
        self.settings.remove("ui/handoff")
        self.settings.sync()
        cmd, env = relaunch_command()
        env["VRG_HANDOFF"] = token
        env["VRG_REOPEN_SETTINGS"] = "1" if reopen else ""
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        self._uninstalling = True                  # no "still running?" question
        self._skip_close_confirm = True            # no goodbye: the new copy takes over
        if os.environ.get("VRG_NO_RELAUNCH"):       # tests
            self._relaunched = (cmd, env)
            self.close()
            return
        subprocess.Popen(cmd, env=env, close_fds=True, creationflags=flags,
                         start_new_session=sys.platform != "win32",
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        self.setEnabled(False)
        import time
        t0 = time.monotonic()

        def wait():
            self.settings.sync()
            if self.settings.value("ui/handoff", "") == token or time.monotonic() - t0 > 12:
                poll.stop()
                self.hide()
                self.close()
                QTimer.singleShot(400, lambda: os._exit(0))   # workers must not keep it alive
        poll = QTimer(self)
        poll.timeout.connect(wait)
        poll.start(80)

    # ---- minimize: glide down and fade, like a normal app window ---------------
    _swoop = None

    def showEvent(self, ev):
        super().showEvent(ev)
        if not getattr(self, "_quiet_window", False):
            self._quiet_window = True
            no_system_animation(self)     # no Windows fade on show/hide/minimize: ours plays

    def _minimize(self):
        if QApplication.platformName() == "offscreen" or self._swoop is not None:
            self.showMinimized()
            return
        shot = self.grab()

        def gone():
            self._swoop = None
            self.showMinimized()          # stays see-through until it is restored
        # the real window goes see-through only once the snapshot is on screen over it
        self._swoop = Swoop(self, shot, False, gone, on_reveal=lambda: self.setWindowOpacity(0.0))

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if (ev.type() == ev.Type.WindowStateChange and not self.isMinimized()
                and self.windowOpacity() < 1.0 and self._swoop is None
                and not getattr(self, "_booting", False)):
            QTimer.singleShot(0, self._restore_swoop)

    def _restore_swoop(self):
        if self.isMinimized() or self._swoop is not None:
            return

        def back():
            self._swoop = None
            self.setWindowOpacity(1.0)
        self._swoop = Swoop(self, self.grab(), True, back)
        QTimer.singleShot(1500, lambda: self.windowOpacity() < 1.0 and not self.isMinimized()
                          and self._swoop is None and self.setWindowOpacity(1.0))   # safety net

    # ---- first start: a thank-you note on the display ---------------------------
    def welcome_if_first(self, force: bool = False) -> bool:
        s = self.settings
        if not force:
            if s.value("welcome/shown", False, type=bool):
                return False
            s.setValue("welcome/shown", True)
            s.sync()
            if int(s.value("stats/count", 0)) > 0:      # used before this version: not new
                return False
        self.welcome = self._crt_card(
            (("THANK YOU", "head"), ("for downloading", ""), ("VERY RARE GRABBER", "head"),
             ("have fun <3", "")), "OK")
        return True

    def _crt_card(self, lines, button: str) -> QFrame:
        """A small card on the display (thank-you, updated); its button puts it away."""
        box = WelcomeBox(self.canvas)
        box.setObjectName("welcome")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 12)
        lay.setSpacing(4)
        for text, name in lines:
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignCenter)
            if name == "done":
                lab.setStyleSheet(f"color: {T['ok']};")
            elif name:
                lab.setObjectName(name)
            lay.addWidget(lab)
        lay.addStretch(1)
        ok = QPushButton(button)
        ok.setObjectName("cardButton")
        ok.setCursor(Qt.PointingHandCursor)

        def away():
            box.hide()
            box.deleteLater()
            self.url_edit.setFocus()
        ok.clicked.connect(lambda: sound.play("click"))
        ok.clicked.connect(away)
        lay.addWidget(ok, alignment=Qt.AlignCenter)
        # sized to its text and centred on the display
        hint = lay.sizeHint()
        w, h = max(370, hint.width()), max(210, hint.height())
        c = SCREEN.boundingRect().center()
        box.setGeometry(round(c.x() - w / 2), round(c.y() - h / 2), w, h)
        box.destroyed.connect(lambda *_: self._cards.remove(box) if box in self._cards else None)
        self._cards.append(box)
        box.show()
        self.keep_cards_on_top()
        return box

    def keep_cards_on_top(self):
        """Cards (thank-you, updated) sit above every control; only the tube's scanlines
        go over them."""
        for box in list(getattr(self, "_cards", [])):
            try:
                if box.isVisible():
                    box.raise_()
            except RuntimeError:                  # already deleted
                self._cards.remove(box)
        self.crt.raise_()


# --------------------------------------------------------------------------- #
# Start-up: nothing shows until everything is ready, then the CRT switches on
# --------------------------------------------------------------------------- #

_CRT_OPEN = preset_curve("fade", 0.32)       # the switch-on line opening into the picture


class CRTPowerOn(QWidget):
    """Covers the display and plays an old-TV switch-on: a bright dot stretches into a
    line, the line opens into the full picture, and a flash fades out."""

    DURATION = 0.55   # seconds

    def __init__(self, parent, reverse: bool = False, done=None):
        super().__init__(parent)
        self.reverse = reverse      # True: switch-off (picture collapses to a line, a dot, dark)
        self._done = done
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        box = SCREEN.boundingRect().toAlignedRect()
        self.setGeometry(box)
        self._path = SCREEN.translated(-box.x(), -box.y())
        self._t = -1.0              # < 0: switched off (all dark)
        self._clock = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._step)

    def start(self):
        import time
        self._clock = time.monotonic()
        self._timer.start(16)
        self.show()
        self.raise_()

    def _step(self):
        import time
        self._t = min(1.0, (time.monotonic() - self._clock) / self.DURATION)
        self.update()
        if self._t >= 1.0:
            self._timer.stop()
            done, self._done = self._done, None
            if self.reverse:
                self._t = -1.0          # stays dark until the caller removes it
                self.update()
            else:
                self.hide()
                self.deleteLater()
            if done:
                done()

    def _art(self, dpr: float) -> QPixmap:
        """The shell, at this widget's offset: wiped out of every frame so the dark glass
        and the flash stay inside the mouth, under the fringe and the rim."""
        if getattr(self, "_shell", None) is None or self._shell.devicePixelRatio() != dpr:
            side = round(SIZE * dpr)
            self._shell = kit_pixmap("shell").scaled(side, side, Qt.IgnoreAspectRatio,
                                                     Qt.SmoothTransformation)
            self._shell.setDevicePixelRatio(dpr)
        return self._shell

    def paintEvent(self, _ev):
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        frame = QPixmap(round(w * dpr), round(h * dpr))
        frame.setDevicePixelRatio(dpr)
        frame.fill(Qt.transparent)
        p = QPainter(frame)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self._path)
        self._paint_frame(p, w, h)
        p.setClipping(False)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        p.drawPixmap(-self.x(), -self.y(), self._art(dpr))
        p.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, frame)
        p.end()

    def _paint_frame(self, p: QPainter, w: int, h: int):
        t = self._t
        if self.reverse and t >= 0:
            t = 1.0 - t * 0.999         # the switch-on, played backwards
        if t < 0:
            p.fillRect(QRectF(0, 0, w, h), QColor(CRT_BG))
            return
        # open area: 0-0.25 dot -> line across, 0.25-0.7 line -> full height
        if t < 0.25:                    # the dot stretches into a line (a small reveal: expo)
            ow, oh = w * (0.04 + 0.96 * ease_expo(t / 0.25)), 3.0
        else:                           # the line opens into the picture (from-rest spring)
            k = _CRT_OPEN(min(1.0, (t - 0.25) / 0.45))
            ow, oh = w, max(3.0, min(h, h * k))
        hole = QPainterPath()
        hole.addRect(QRectF((w - ow) / 2, (h - oh) / 2, ow, oh))
        cover = QPainterPath()
        cover.addRect(QRectF(0, 0, w, h))
        p.fillPath(cover.subtracted(hole), QColor(CRT_BG))           # still-dark glass
        # phosphor latency: the picture does not pop in, it rises on a sine-like flank
        import math
        rise = math.sin(math.pi / 2 * min(1.0, max(0.0, (t - 0.25) / 0.75)))
        veil = QColor(CRT_BG)
        veil.setAlpha(round(170 * (1 - rise)))
        p.fillPath(hole, veil)
        # phosphor flash: only the thin line glows; once it opens there is no bright wash
        # over the picture (a large light area read as a white artifact)
        flash = 1 - ease_soft(min(1.0, t / 0.4))
        c = QColor(PHOS)
        c.setAlpha(round(60 * flash) if oh > 40 else round(200 * flash))
        p.fillPath(hole, c)
        # soft edges: the picture fades into the dark glass instead of a hard-cut band
        from PySide6.QtGui import QLinearGradient
        top, bot, f = (h - oh) / 2, (h + oh) / 2, min(16.0, oh / 2)
        dark, clear = QColor(CRT_BG), QColor(CRT_BG)
        clear.setAlpha(0)
        for y0, y1 in ((top, top + f), (bot, bot - f)):
            g = QLinearGradient(0, y0, 0, y1)
            g.setColorAt(0, dark)
            g.setColorAt(1, clear)
            p.fillRect(QRectF((w - ow) / 2, min(y0, y1), ow, f), g)
        if oh < 40:     # the bright scan line glows a little into the glass around it
            halo = QColor(c)
            halo.setAlpha(round(70 * flash))
            g = QLinearGradient(0, h / 2 - 14, 0, h / 2 + 14)
            g.setColorAt(0, QColor(0, 0, 0, 0))
            g.setColorAt(0.5, halo)
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(QRectF((w - ow) / 2, h / 2 - 14, ow, 28), g)
            line = QColor(PHOS_HI if not OLED else PHOS)
            line.setAlpha(round(230 * flash))
            p.fillRect(QRectF((w - ow) / 2, h / 2 - 1, ow, 2), line)


def no_system_animation(w: QWidget) -> None:
    """Windows plays its own fade/zoom when a window shows, hides or minimizes, and a
    see-through window can flash white in it: turn that off, our own motion replaces it."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import ctypes
        on = ctypes.c_int(1)
        # DWMWA_TRANSITIONS_FORCEDISABLED = 3
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(w.winId()), 3, ctypes.byref(on),
                                                   ctypes.sizeof(on))
    except Exception:
        pass


class Motion(QWidget):
    """A window animation played on a snapshot in its own see-through window, so the real
    window can hide or show at once. No fading: the art stays solid, only its size and place
    move. The clock starts on the first painted frame, so no frame is skipped at the start."""

    DURATION = 0.3
    EXTRA = (0, 0, 0, 0)        # room around the window the motion needs (l, t, r, b)

    def __init__(self, win: QWidget, done, shot: QPixmap | None = None, hide_win: bool = False,
                 on_reveal=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._shot = shot if shot is not None else win.grab()
        self._done = done
        self._win = win
        self._hide_win = hide_win
        self._on_reveal = on_reveal
        self._shown = False
        l, t, r, b = self.EXTRA
        self.setGeometry(win.geometry().adjusted(-l, -t, r, b))
        self._origin = QPointF(l, t)
        self._t = 0.0
        self._clock = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._step)
        # shown fully see-through: nothing (no white first frame) is visible until the first
        # frame of the snapshot is painted, then it appears and the real window steps aside
        self.setWindowOpacity(0.0)
        no_system_animation(self)
        self.show()
        self._timer.start(5)

    def _reveal(self):
        self._shown = True
        self.setWindowOpacity(1.0)
        if self._hide_win:
            self._win.hide()
        if self._on_reveal:
            self._on_reveal()

    def state(self, t: float) -> tuple[float, float]:
        """(scale, drop in px) at time t in 0..1."""
        return 1.0, 0.0

    def _step(self):
        import time
        if self._clock is None:
            return
        if not self._shown:
            self._reveal()
        self._t = min(1.0, (time.monotonic() - self._clock) / self.DURATION)
        self.repaint()
        if self._t >= 1.0:
            self._timer.stop()
            self._done()            # real window shows (or closes) first: no blank frame
            QTimer.singleShot(20, self._finish)

    def _finish(self):
        self.setWindowOpacity(0.0)      # gone without a system fade
        self.hide()
        self.deleteLater()

    def paintEvent(self, _ev):
        import time
        if self._clock is None:
            self._clock = time.monotonic()
        k, dy = self.state(self._t)
        if k <= 0.004:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        dpr = self._shot.devicePixelRatio()
        w, h = self._shot.width() / dpr, self._shot.height() / dpr
        tgt = QRectF(0, 0, w * k, h * k)
        tgt.moveCenter(self._origin + QPointF(w / 2, h / 2 + dy))
        p.drawPixmap(tgt, self._shot, QRectF(self._shot.rect()))
        p.end()


_GOODBYE, _GOODBYE_S = release("soft", 4.0)      # lets go: a small inhale, then gone
_HELLO_S = 0.5
_HELLO = preset_curve("soft", _HELLO_S)           # grows from rest, settles (~3% over)
_SWOOP_S = 0.32
_SWOOP_AWAY = preset_curve("fade", _SWOOP_S)      # minimize: quick, no bounce
_SWOOP_BACK = preset_curve("soft", _SWOOP_S)      # restore: soft landing


class Goodbye(Motion):
    """Close (D3 Motion spring, 'soft' preset let go with a small outward push): the head
    breathes in a hair, then shrinks into its centre and is gone."""

    DURATION = _GOODBYE_S

    def __init__(self, win: QWidget, done, shot: QPixmap | None = None):
        super().__init__(win, done, shot, hide_win=True)

    @staticmethod
    def scale_at(t: float) -> float:
        return _GOODBYE(t)

    def state(self, t):
        return self.scale_at(t), 0.0


class Hello(Goodbye):
    """Open (from-rest 'soft' spring): the head grows out of its centre and settles."""

    DURATION = _HELLO_S

    def __init__(self, win: QWidget, done, shot: QPixmap | None = None):
        Motion.__init__(self, win, done, shot)

    @staticmethod
    def scale_at(t: float) -> float:
        return _HELLO(t)


class Swoop(Motion):
    """Minimize: the head shrinks away while sliding down toward the taskbar ('fade' spring).
    Restore plays it backwards on a 'soft' spring for a gentle landing."""

    DURATION = _SWOOP_S
    DROP = 160        # px it travels down
    EXTRA = (0, 0, 0, DROP)

    def __init__(self, win: QWidget, shot: QPixmap, back: bool, done, on_reveal=None):
        self._back = back
        super().__init__(win, done, shot, on_reveal=on_reveal)

    @classmethod
    def state_at(cls, t: float, back: bool) -> tuple[float, float]:
        """(scale, drop px) at time t in 0..1."""
        k = 1 - _SWOOP_BACK(t) if back else _SWOOP_AWAY(t)
        k = min(1.0, max(-0.04, k))             # the landing may settle a hair past home
        return 1 - k, cls.DROP * k

    def state(self, t):
        return self.state_at(t, self._back)


class _NoTooltips(QWidget):
    """Hover explanations (tooltips) are off everywhere in this design (1600miai-cmyk's call)."""

    def eventFilter(self, _obj, ev):
        from PySide6.QtCore import QEvent
        return ev.type() == QEvent.ToolTip


def launch(app, make_window):
    """Load everything with nothing on screen, then show the finished window in one go
    and switch its display on. Returns the window."""
    from .core import preload

    # The window doesn't wait for the download engine: yt-dlp (and the ffmpeg / JS lookups)
    # warms up in the background once the opening motion and the screen switch-on are over,
    # so it never steals frames from them. A download started earlier just imports it.
    def warm():
        def work():
            preload()
            from . import users
            users.hello()                   # ACTIVE USERS: counts this computer once
            from .updater import cleanup_temp
            cleanup_temp()                  # old update downloads
        threading.Thread(target=work, daemon=True).start()
    app._no_tips = _NoTooltips()
    app.installEventFilter(app._no_tips)
    win = make_window()
    win.ensurePolished()
    win.grab()                      # lays out and paints every widget once, off screen
    scr = app.primaryScreen().availableGeometry()
    win.move(scr.center() - win.rect().center())
    spot = str(win.settings.value("ui/center", ""))   # after a size change: same place
    if spot:
        win.settings.remove("ui/center")
        try:
            x, y = (int(v) for v in spot.split(","))
            r = win.devicePixelRatioF()
            from PySide6.QtCore import QPoint
            win.move(QPoint(round(x / r), round(y / r)) - win.rect().center())
        except ValueError:
            pass
    power = CRTPowerOn(win.canvas)  # display starts switched off
    power.show()
    power.raise_()
    shot = win.grab()               # the finished window, screen dark

    handoff = os.environ.pop("VRG_HANDOFF", "")          # restarted for a new size
    reopen = os.environ.pop("VRG_REOPEN_SETTINGS", "")

    def arrived():
        win.setWindowOpacity(1.0)   # the real window (already painted) takes the snapshot's place...
        win.show()
        win._booting = False
        power.start()               # ...and its screen switches on
        QTimer.singleShot(1500, warm)
        if handoff:
            win.settings.setValue("ui/handoff", handoff)   # the old copy can go now
            win.settings.sync()
            if reopen:
                QTimer.singleShot(450, win._show_settings)
        elif not win.greet_after_update():
            QTimer.singleShot(1100, win.welcome_if_first)   # once the screen is on

    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.platformName() == "offscreen" or handoff:
        arrived()                   # a resize restart shows at once, no pop-in
    else:
        # the window is put on screen fully see-through first, so its first (possibly blank)
        # frame is never seen; the opening motion plays over it, then it turns visible
        win._booting = True
        win.setWindowOpacity(0.0)
        win.show()
        win._hello = Hello(win, arrived, shot)   # grows in with a soft spring
        # the opening sound: only on a real start (not a size/theme relaunch, which skips
        # Hello, and not right after an update, which greets with its own sound)
        if not win.settings.value("update/from", ""):
            sound.play("start")

        def never_stuck():                         # whatever happens, the window ends up visible
            if win.windowOpacity() < 1.0 and not win.isMinimized() and win._swoop is None:
                arrived()
        QTimer.singleShot(3000, never_stuck)
    return win
