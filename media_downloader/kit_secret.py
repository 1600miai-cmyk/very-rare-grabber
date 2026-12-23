"""Type SATURN in the link field: the display switches over to a movie."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QWidget

from . import kit_theme as kt
from .kit_screen import CRTPowerOn


class SecretMovie:
    """KitWindow's hidden movie."""

    SECRET_WORD = "SATURN"
    _secret = False

    def _check_secret(self, text: str):
        if text.strip().upper() == self.SECRET_WORD and not self._secret and not self.busy:
            QTimer.singleShot(0, self._secret_start)

    def _screen_widgets(self):
        box = kt.SCREEN.boundingRect().toRect()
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
            box = kt.SCREEN.boundingRect()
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
