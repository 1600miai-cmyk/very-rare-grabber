"""The window's popups (Info, Settings, questions, queue) and the cards on its display."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSlider,
    QVBoxLayout,
)

from . import kit_theme as kt, sound
from .gui import COL_FORMAT, COL_STATUS, COL_TITLE, stored_number
from .kit_theme import T, THEME_DIRS, human_size, kit_css, scale_css
from .kit_widgets import KitCombo, KitPopup, NotchSlider, WelcomeBox


class Popups:
    """KitWindow's popups and cards."""

    def _center_popup(self, d: QDialog):
        """Put a popup right in the middle of the display (its real size, laid out first)."""
        hint = d.sizeHint()
        d.resize(max(d.width(), hint.width()), max(d.height(), hint.height()))
        mid = self.canvas.mapToGlobal(kt.SCREEN.boundingRect().center().toPoint())
        d.move(mid - d.rect().center())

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
        self._center_popup(d)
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
        self._center_popup(d)
        d.exec()

    REPO_URL = "https://github.com/1600miai-cmyk/very-rare-grabber"

    def _show_info(self):
        from . import __version__
        d, lay = self._popup("Info")
        s = self.settings
        count = stored_number(s, "stats/count")
        ver = f"v{__version__}"
        link = QLabel(f'<a href="{self.REPO_URL}" style="color:{kt.PHOS_HI}; text-decoration:underline;">{ver}</a>')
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
                     ("Total size", human_size(stored_number(s, "stats/bytes")))):
            r = QHBoxLayout()
            r.setSpacing(12)
            a, b = QLabel(k), QLabel(v)
            a.setStyleSheet(f"color: {kt.PHOS_DIM};")
            r.addWidget(a)
            r.addStretch(1)
            r.addWidget(b)
            lay.addLayout(r)
        # how many computers have the app right now: asked again every time Info opens
        from . import users
        r = QHBoxLayout()
        r.setSpacing(12)
        a, active = QLabel("ACTIVE USERS"), QLabel("…")
        a.setStyleSheet(f"color: {kt.PHOS_DIM};")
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
        self._center_popup(d)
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
        cap.setStyleSheet(f"color: {kt.PHOS_DIM};")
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
        tcap.setStyleSheet(f"color: {kt.PHOS_DIM};")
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
        self._center_popup(d)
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

    # ---- first start: a thank-you note on the display ---------------------------
    def welcome_if_first(self, force: bool = False) -> bool:
        s = self.settings
        if not force:
            if s.value("welcome/shown", False, type=bool):
                return False
            s.setValue("welcome/shown", True)
            s.sync()
            if stored_number(s, "stats/count") > 0:      # used before this version: not new
                return False
        self.welcome = self._crt_card(
            (("THANK YOU", "head"), ("for downloading", ""), ("RARE GRABBER", "head"),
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
        c = kt.SCREEN.boundingRect().center()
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
