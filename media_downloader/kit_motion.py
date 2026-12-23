"""Window motions (open, close, minimize, restore), played on a snapshot of the window."""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from .motion import preset_curve, release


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
