"""The head and its display: the painted shell, the CRT glass over the controls and the
switch-on / switch-off of the tube."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBitmap, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient, QRegion,
)
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QWidget

from . import kit_theme as kt
from .kit_theme import (
    PREVIEW_DIM, SIZE, T, TITLE_BANNER_PX, TITLE_BANNER_SPACING, TITLE_TEXT, kit_pixmap, mix, pixel_font, rect,
)
from .motion import expo as ease_expo, preset_curve, soft as ease_soft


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
        box = kt.SCREEN.boundingRect().toAlignedRect()
        self.setGeometry(box)
        self._path = kt.SCREEN.translated(-box.x(), -box.y())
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
        if not kt.OLED:
            self._idle.start()

    def refresh(self):
        """Take a fresh look at the display on the next tick (its text just changed)."""
        self._bleed_at = 0.0

    IDLE_BAND_S = 7.0       # seconds for the refresh band to roll top to bottom
    BLEED_EVERY = 0.9       # seconds between fresh looks at what's on screen

    def _tick(self):
        win = self.window()
        if not self.isVisible() or not win.isVisible() or win.isMinimized() or win.windowOpacity() < 0.5:
            return
        if QGuiApplication.platformName() != "offscreen" and not win.isActiveWindow():
            return                      # in the background: the tube holds still, no CPU
        now = time.monotonic()
        if self._born is None:
            self._born = now
        sig = self._layout_sig()
        if sig != getattr(self, "_sig", None):  # something appeared, moved or went away:
            self._sig = sig                     # look again now, never glow a stale picture
            self._bleed_at = 0.0
        if self.still:
            if self._bleed is not None or getattr(self, "_bloom", None) is not None:
                self._bleed = self._bloom = None
                self.update()
        elif now - self._bleed_at > self.BLEED_EVERY:
            self._bleed_at = now
            self._bleed = self._grab_bleed()
            self._flick = self._flicker(now - self._born)
            self.update()               # the whole glass, a couple of times a second               # the whole glass, a couple of times a second
            return
        # in between, only the strip the refresh band moves through
        y = self._band_y(now - self._born)
        band = QRect(0, round(y - 70), self.width(), 150)
        if band.intersects(self.rect()):
            self.update(band)

    def _layout_sig(self):
        parent = self.parentWidget()
        if parent is None:
            return None
        # what each control shows, too (a new format, typed text, a status, a hover): the
        # glow is redone on the next tick, so old text never glows under the new one
        def look(c):
            if isinstance(c, QLineEdit):
                return c.text(), c.hasFocus(), c.property("error"), c.cursorPosition()
            if isinstance(c, QComboBox):
                return c.currentIndex(), c.underMouse(), c.hasFocus()
            if isinstance(c, QLabel):
                return c.text(), c.property("state")
            if isinstance(c, QAbstractButton):
                return c.text(), c.isEnabled(), c.isDown(), round(getattr(c, "_amt", 0.0), 2), \
                    round(getattr(c, "_pink", 0.0), 2)
            return None
        return tuple((id(c), c.isVisible(), c.geometry().getRect(), look(c)) for c in parent.children()
                     if isinstance(c, QWidget) and c is not self and c not in self.skip)

    def _band_y(self, t: float) -> float:
        return (t % self.IDLE_BAND_S) / self.IDLE_BAND_S * (self.height() + 120) - 60

    @staticmethod
    def _flicker(t: float) -> int:
        return max(0, round(3 + 2 * math.sin(t * 7.3) + 1.5 * math.sin(t * 17.9)))

    def _grab_bleed(self) -> QPixmap | None:
        """What the display shows right now, turned into phosphor bleed: a soft glow plus a
        red ghost to the right and a blue one to the left, like light spilling on old glass."""
        parent = self.parentWidget()
        if parent is None:
            return None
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
        if kt.OLED:                        # true black: no glass, no scanlines, just a thin edge
            p.setClipping(False)
            edge = QColor(kt.GLOW)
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
        edge = QColor(kt.GLOW)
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
        if self._grabbing:              # being looked at for the bleed: show nothing
            return
        if self._cache is None or self._cache.devicePixelRatio() != dpr:
            self._cache = self._render(dpr)
        p = QPainter(self)
        if not kt.OLED:
            self._paint_idle(p)
        p.drawPixmap(0, 0, self._cache)
        if not kt.OLED and getattr(self, "_bloom", None) is not None:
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
        self.update(kt.SCREEN.boundingRect().toAlignedRect())

    def set_video(self, img: QImage | None):
        self.video = blue_tint(img) if img is not None and not img.isNull() else None
        self.update(kt.SCREEN.boundingRect().toAlignedRect())
        for crt in self.findChildren(CRTOverlay):
            crt.refresh()               # the glow follows the new picture at once (no ghost)

    def shape_mask(self) -> QRegion:
        """Where the window has pixels: the shell plus the display it holds."""
        img = self._src.scaled(SIZE, SIZE, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).toImage()
        shell = QRegion(QBitmap.fromImage(img.createAlphaMask(Qt.ThresholdAlphaDither)))
        return shell.united(QRegion(kt.SCREEN.toFillPolygon().toPolygon()))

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
        box = kt.SCREEN.boundingRect()
        p.save()
        p.setClipPath(kt.SCREEN)
        tube = QRadialGradient(box.center(), box.width() * 0.62)       # lit tube, darker corners
        tube.setColorAt(0, QColor(kt.CRT_CORE))
        tube.setColorAt(1, QColor(kt.CRT_BG))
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
        p.setClipPath(kt.SCREEN)                # the glow stays inside the display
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
            box = kt.SCREEN.boundingRect()
            p.save()
            p.setClipPath(kt.SCREEN)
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
            box = kt.SCREEN.boundingRect()
            p.save()
            p.setClipPath(kt.SCREEN)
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
        box = kt.SCREEN.boundingRect().toAlignedRect()
        self.setGeometry(box)
        self._path = kt.SCREEN.translated(-box.x(), -box.y())
        self._t = -1.0              # < 0: switched off (all dark)
        self._clock = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._step)

    def start(self):
        self._clock = time.monotonic()
        self._timer.start(16)
        self.show()
        self.raise_()

    def _step(self):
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
            p.fillRect(QRectF(0, 0, w, h), QColor(kt.CRT_BG))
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
        p.fillPath(cover.subtracted(hole), QColor(kt.CRT_BG))           # still-dark glass
        # phosphor latency: the picture does not pop in, it rises on a sine-like flank
        rise = math.sin(math.pi / 2 * min(1.0, max(0.0, (t - 0.25) / 0.75)))
        veil = QColor(kt.CRT_BG)
        veil.setAlpha(round(170 * (1 - rise)))
        p.fillPath(hole, veil)
        # phosphor flash: only the thin line glows; once it opens there is no bright wash
        # over the picture (a large light area read as a white artifact)
        flash = 1 - ease_soft(min(1.0, t / 0.4))
        c = QColor(kt.PHOS)
        c.setAlpha(round(60 * flash) if oh > 40 else round(200 * flash))
        p.fillPath(hole, c)
        # soft edges: the picture fades into the dark glass instead of a hard-cut band
        top, bot, f = (h - oh) / 2, (h + oh) / 2, min(16.0, oh / 2)
        dark, clear = QColor(kt.CRT_BG), QColor(kt.CRT_BG)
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
            line = QColor(kt.PHOS_HI if not kt.OLED else kt.PHOS)
            line.setAlpha(round(230 * flash))
            p.fillRect(QRectF((w - ow) / 2, h / 2 - 1, ow, 2), line)
