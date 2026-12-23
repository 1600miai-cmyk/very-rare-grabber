"""The controls on the shell and the display: buttons, drop-downs, slider, bar, popup window."""
from __future__ import annotations

import json
import os
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QDialog, QFrame, QSlider, QWidget,
)

from . import kit_theme as kt, sound
from .kit_motion import no_system_animation
from .kit_theme import PINK, SIZE, T, TINY_PX, kit_pixmap, mix
from .motion import Spring, soft as ease_soft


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
        if ev.type() == QEvent.EnabledChange and not self.isEnabled() and self._amt:
            self._hover_to(0.0)
        super().changeEvent(ev)

    def _paint_shine(self, p: QPainter, shape: QPainterPath):
        """A faint diagonal sheen, strongest at full hover."""
        if self._amt <= 0.01 or not self.isEnabled():
            return
        r = shape.boundingRect()
        if kt.OLED:    # flat black buttons: a faint cyan glow inside the outline, no white sheen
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
                with open(os.path.join(kt.ART_DIR, "rings.json")) as f:
                    self._oled_ring_cache = tuple(json.load(f)[name])
            except (OSError, KeyError, ValueError):
                w, h = self._pm.width(), self._pm.height()
                self._oled_ring_cache = (w / 2, h / 2, min(w, h) / 2 - 3)
        return self._oled_ring_cache

    def _ring_rect(self) -> QRectF:
        if kt.OLED and self.shape == "round":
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
            line = 3.4 * self.width() / self._pm.width() if kt.OLED else 0.0   # OLED outline width
            cut = line * 1.8                                 # inside the outline, art only
            q.drawEllipse(ring.adjusted(cut, cut, -cut, -cut))  # soft-edged circle first...
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.drawPixmap(self.rect(), self._pm)              # ...then the art only inside it
            if kt.OLED:    # the outline drawn here as one clean circle (the crop can clip it)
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
        p.setPen(QColor(kt.PHOS_LINE))
        p.setBrush(QColor(26, 10, 18, 200))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setRenderHint(QPainter.Antialiasing, False)
        ink = QColor(kt.PHOS_HI if self.underMouse() else kt.PHOS)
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
            q.fillPath(kt.SCREEN, Qt.black)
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
                self._shown.to(v)
                if not self._fill.isActive():
                    self._fill_clock = time.monotonic()
                    self._fill.start()
        self.update()

    def _fill_step(self):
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


def phosphor(pm: QPixmap, color: str = kt.PHOS) -> QPixmap:
    """Recolour a light-on-transparent crop in phosphor blue."""
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out
