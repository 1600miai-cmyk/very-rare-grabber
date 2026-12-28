"""The Very Rare design (default): the glossy round head from the design kit.

The shell artwork, button crops and positions come straight from the kit (media_downloader/kit/,
made by tools/make_theme.py). Every control sits inside the dark display; the lower rim
stays empty and, like the hair, drags the window.
"""
from __future__ import annotations

import os
import queue
import stat
import threading

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Slot
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QTableWidget, QWidget,
)

from . import kit_theme as kt, sound
from .converter import ConvertJob, local_files
from .core import BROWSERS, FORMATS, GIF_FPS
from .gui import MainWindow, app_size, stored_number
from .kit_motion import Goodbye, Hello, Swoop, no_system_animation
from .kit_popups import Popups
from .kit_screen import CRTOverlay, CRTPowerOn, KitCanvas
from .kit_secret import SecretMovie
from .kit_theme import DONE, SIZE, kit_css, load_pixel_font, pixel_font, rect, saved_theme, set_theme
from .kit_update import Updates
from .kit_widgets import ArtButton, KitCombo, PixelButton, SegmentBar, VolumeControl
from .preview import Previewer


class KitWindow(Popups, Updates, SecretMovie, MainWindow):
    """The Very Rare design. Same engine and queue as every other skin."""

    theme_override: str | None = None       # tests: build with this theme

    def _build_ui(self):
        self._cards = []                      # cards shown on the display (thank-you, updated)
        set_theme(self.theme_override or saved_theme())
        self.theme = kt.THEME
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        mono = load_pixel_font()
        self._mono = mono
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

        def art(name, tip, slot, spot=""):
            b = place(ArtButton(name, tip), spot or name)
            b.clicked.connect(slot)
            return b

        def prefix(edit, text, name):
            """A dim label inside a text box, before what is typed."""
            lab = QLabel(text, edit)
            lab.setObjectName("prefix")
            lab.setAttribute(Qt.WA_TransparentForMouseEvents)
            lab.ensurePolished()              # the style sheet's font, not the default
            width = lab.fontMetrics().horizontalAdvance(text + " ")
            lab.setGeometry(9, 0, width, rect(name)[3])
            lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            edit.setTextMargins(width + 2, 0, 0, 0)
            return lab

        # ---- shell buttons
        self.min_btn = art("minimize", "Minimize", self._minimize)
        self.close_btn = art("close", "Close", self.close)
        self.min_btn.pressed.connect(press)
        self.close_btn.pressed.connect(press)
        # the top side button (the kit's "queue" spot) shows the app info
        self.info_btn = art("info", "About", self._show_info, spot="queue")
        # the bottom side button keeps the kit's stats art but opens Settings
        self.stats_btn = art("stats", "Settings", self._show_settings)

        # ---- tabs: each one keeps what was typed in it
        self._tab_text = {}
        self.download_tab = pix("tabDownload", "DOWNLOAD", "Download a link", lambda: self._open_tab(False))
        self.convert_tab = pix("tabConvert", "CONVERT", "Convert your own files", lambda: self._open_tab(True))
        for tab in (self.download_tab, self.convert_tab):
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
        self.download_tab.setChecked(True)

        # ---- link (or files) + format
        self.url_edit = place(QLineEdit(), "url")
        self.url_edit.setObjectName("url")
        self.url_edit.returnPressed.connect(self._add_job)
        self.url_edit.textChanged.connect(self._clear_url_error)
        self.url_edit.textEdited.connect(self._check_secret)
        self.url_prefix = prefix(self.url_edit, "LINK", "url")
        self.paste_btn = pix("paste", "PASTE", "", self._paste_or_pick)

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
        self.out_edit = place(QLineEdit(), "destination")
        self.out_edit.setAccessibleName("Save to")
        prefix(self.out_edit, "SAVE", "destination")
        self.browse_btn = pix("browse", "...", "Choose folder", self._browse)

        # ---- status
        # the job's file name on the left, the status (eating, COMPLETED !) on the right;
        # with no job, the status alone takes the whole line
        self.title_label = place(QLabel(), "filename")
        self.title_label.setObjectName("filename")
        self.title_label.hide()
        self.name_label = place(QLabel(), "filename")
        self.name_label.setObjectName("stat")
        self.bar = place(SegmentBar(), "progress")
        self.title_label.raise_()           # the status text sits inside the bar
        self.name_label.raise_()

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
        self.table = QTableWidget(0, 4, hidden)     # the queue model
        self.log_view = QPlainTextEdit(hidden)
        self.log_view.setMaximumBlockCount(2000)
        self.footer = QLabel(hidden)

        # ---- live preview of the link, playing in the display behind the controls
        box = kt.SCREEN.boundingRect()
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
        self._secret_vol = place(VolumeControl(stored_number(self.settings, "secret/volume", 1.0, float)),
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
        # keyboard order follows the screen: tabs, link, format, quality, folder, then DOWNLOAD
        for a, b in ((self.download_tab, self.convert_tab), (self.convert_tab, self.url_edit),
                     (self.url_edit, self.paste_btn), (self.paste_btn, self.format_combo), (self.format_combo, self.quality_combo),
                     (self.quality_combo, self.out_edit), (self.out_edit, self.download_btn)):
            self.setTabOrder(a, b)
        self._title = ""
        self._previewing = False
        self._job_file = ""
        self._last_status = None
        self._set_status("Ready", state="idle")
        self._show_mode()

        self.format_combo.currentTextChanged.connect(self._on_format_changed)
        self._on_format_changed(self.format_combo.currentText())

    # ---- event pump: idle when nothing runs; progress collapsed to the latest -------
    def _drain_events(self):
        batch = []
        for _ in range(500):
            try:
                batch.append(self.worker.events.get_nowait())
            except queue.Empty:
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
        running = name == kt.EATING        # a download runs: no text, just the bar filling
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
        self.bar.setToolTip(" ".join(t for t in (job, percent, size, speed) if t) if running else "")
        lab.style().unpolish(lab)
        lab.style().polish(lab)
        if self._last_status != (name, state):
            self._last_status = (name, state)
            self.crt.refresh()          # a new message: the bleed follows at once (no ghost)

    def _job_name(self) -> str:
        """The file being downloaded (or just downloaded), for the left of the status line."""
        return self._job_file or self._title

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

    def _mode_for(self, text: str) -> bool:
        """Files open the CONVERT tab and a link the DOWNLOAD tab. Anything else stays where it is."""
        if super()._mode_for(text):
            return True
        return self.converting and not text.strip().lower().startswith(("http://", "https://"))

    def _open_tab(self, converting: bool):
        if converting == self.converting:
            return
        self._tab_text[self.converting] = self.url_edit.text()
        text = self._tab_text.get(converting, "")
        self._set_mode(converting)
        self.url_edit.setText(text)

    def _set_mode(self, converting: bool):
        self._tab_text.pop(converting, None)    # what is in the field now replaces it
        super()._set_mode(converting)

    def _show_mode(self):
        on = self.converting
        (self.convert_tab if on else self.download_tab).setChecked(True)
        self.download_btn.setText("CONVERT" if on else "DOWNLOAD")
        self.download_btn.setAccessibleName("Convert" if on else "Download")
        self.url_prefix.setText("FILE" if on else "LINK")
        self.url_edit.setPlaceholderText("Choose or drop files" if on else "YouTube, X or Insta link")
        self.url_edit.setAccessibleName("Files" if on else "Link")
        self.paste_btn.setText("FILES" if on else "PASTE")
        self.paste_btn.setAccessibleName("Choose files to convert" if on else "Paste the link from the clipboard")
        self._clear_url_error()

    def _paste_or_pick(self):
        if self.converting:
            self._pick_files()
        else:
            self._paste()

    def _new_jobs(self, sources):
        jobs = super()._new_jobs(sources)
        if self.converting:
            for job in jobs:
                job.gif_duration = 0.0      # no length choice in this design: the whole clip
        return jobs

    def _add_job(self):
        if getattr(self, "_updating", False):      # the app is about to restart
            return self._url_error("Wait for the update")
        if self.converting:
            text = self.url_edit.text().strip()
            if not local_files(text):       # a file may have gone since it was picked
                return self._url_error("That file isn't there" if text else "Choose a file first")
        else:
            urls = self.url_edit.text().split()
            if not urls:
                return self._url_error("Paste a link first")
            bad = [u for u in urls if not u.lower().startswith(("http://", "https://"))]
            if bad:
                return self._url_error("Not a web link (http/https) or a file")
            active = {job.source for _row, job in self.queue}
            if self.busy:
                active.add(self.running_job.source)
            if any(u in active for u in urls):
                return self._url_error("Already downloading that")
        self._clear_url_error()
        sound.play("download")                # disc sound (50% volume, fades out)
        self.download_btn.hold_pink()   # pink while it works, fades back to blue at the end
        super()._add_job()

    def _pump(self):
        was_busy = self.busy
        super()._pump()
        if self.busy and not self._pump_timer.isActive():
            self._pump_timer.start(50)
        if self.busy and not was_busy:
            self._start_preview(self.running_job.source)
            self._title = ""
            self._job_file = ""
            self.bar.setValue(None)
            self._set_status(kt.EATING, state="")

    @Slot(int, float, str)
    def _on_progress(self, row, pct, text):
        super()._on_progress(row, pct, text)
        parts = [t.strip() for t in text.split("·")]
        size = next((t for t in parts if " / " in t), "")
        speed = next((t for t in parts if t.endswith("/s")), "")
        if not size and not speed:      # Fetching info… / Converting… / Making GIF…
            size = text
        self.bar.setValue(None if pct < 0 else pct)
        self._set_status(kt.EATING, "" if pct < 0 else f"{int(pct)}%",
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
                os.chmod(info, os.stat(info).st_mode | stat.S_IWRITE)   # never leave it read-only
                nbytes = os.path.getsize(info)
            except OSError:
                nbytes = 0
            if not isinstance(self.running_job, ConvertJob):    # they count downloads
                self._bump_stats(nbytes)
            self._job_file = os.path.basename(info) if info else ""
            self._set_status(DONE, state="done", tip=info)
            sound.play("complete")          # finished chime (50% volume)
        elif info == "Cancelled":
            self.bar.setValue(0)
            self._set_status("Cancelled", state="idle")
        else:
            self.bar.setValue(0)
            self._set_status(info.splitlines()[0] if info else "It failed", state="error", tip=info)
        self._title = ""
        self._job_file = ""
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
                doing = "converting" if isinstance(self.running_job, ConvertJob) else "downloading"
                if not self._confirm(f"Still {doing}", "Stop it and close?", "STOP + CLOSE", "KEEP"):
                    ev.ignore()
                    return
            if (self.isVisible() and not getattr(self, "_skip_close_confirm", False)
                    and QGuiApplication.platformName() != "offscreen"):
                ev.ignore()
                self._goodbye = Goodbye(self, self._finish_close)  # shrink, bounce, gone
                return
        self.previewer.stop()
        self._frame_timer.stop()
        super().closeEvent(ev)
    def _finish_close(self):
        self._goodbye = None
        self._goodbye_done = True
        # the motion has already hidden the window, and Qt only ends the app by itself when a
        # visible window closes: without this it stays in memory with nothing on screen
        if self.close():
            QApplication.exit(0)

    # ---- stats ------------------------------------------------------------
    def _bump_stats(self, nbytes: int):
        s = self.settings
        s.setValue("stats/count", stored_number(s, "stats/count") + 1)
        s.setValue("stats/bytes", stored_number(s, "stats/bytes") + nbytes)

    def _uninstall(self):
        sound.play("click")                    # it opens a question: one click sound, not two
        super()._uninstall()
        if not getattr(self, "_uninstalling", False):
            sound.play("click")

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


class _NoTooltips(QWidget):
    """Hover explanations (tooltips) are off everywhere in this design."""

    def eventFilter(self, _obj, ev):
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
