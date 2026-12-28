"""PySide6 desktop UI."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import traceback

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCursor, QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__
from .converter import (CONVERT_FORMATS, INPUT_EXTS, ORIGINAL, VIDEO_TARGETS, Converter, ConvertJob,
                        convert_qualities, files_text, local_files)
from .core import (BROWSERS, FORMATS, GIF_FPS, Downloader, Job,
                   default_download_dir, find_ffmpeg, find_js_runtime, qualities_for)

COL_TITLE, COL_FORMAT, COL_STATUS, COL_PROGRESS = range(4)


def stored_number(settings, key, default=0, cast=int):
    """A number kept in the settings. A damaged value counts as the default."""
    try:
        return cast(settings.value(key, default))
    except (TypeError, ValueError):
        return default


class _Events:
    """Thread-safe mailbox: the worker thread posts, the GUI thread drains on a timer.
    (Avoids any chance of widget code running on the worker thread.)"""

    def __init__(self, name):
        self.name = name
        self.box = None

    def emit(self, *args):
        self.box.put((self.name, args))


class Worker(QObject):
    """Processes jobs one at a time on a background thread."""

    def __init__(self):
        super().__init__()
        self.current: Downloader | Converter | None = None
        self.stop = threading.Event()      # Cancel clicked before the job really started
        self.events: queue.Queue = queue.Queue()
        for n in ("progress", "title", "log", "finished"):
            ev = _Events(n)
            ev.box = self.events
            setattr(self, n, ev)

    @Slot(int, object)
    def run_job(self, row: int, job: Job | ConvertJob):
        dl = (Converter if isinstance(job, ConvertJob) else Downloader)(
            job,
            on_progress=lambda p, s: self.progress.emit(row, p, s),
            on_log=lambda m: self.log.emit(m),
            on_title=lambda t: self.title.emit(row, t),
        )
        self.current = dl
        if self.stop.is_set():
            dl.cancel()
        try:
            path = dl.run()
            self.finished.emit(row, True, path)
        except Exception as e:  # noqa: BLE001
            if dl.cancel_event.is_set():
                self.finished.emit(row, False, "Cancelled")
            else:
                self.log.emit(traceback.format_exc())
                msg = str(e).replace("ERROR: ", "").strip() or e.__class__.__name__
                self.finished.emit(row, False, msg)
        finally:
            self.current = None


class MainWindow(QMainWindow):
    start_job = Signal(int, object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Rare Grabber {__version__}")
        self.resize(900, 640)
        self.settings = QSettings("VeryRareGrabber", "VeryRareGrabber")
        self.queue: list[tuple[int, Job | ConvertJob]] = []
        self.running_job: Job | ConvertJob | None = None
        self.converting = False         # the link field holds files, not links
        self._picks: dict[bool, tuple[str, str]] = {}   # format + quality left in the other mode
        self.busy = False
        self.results: dict[int, str] = {}

        self._build_ui()
        self.url_edit.textChanged.connect(self._on_source_changed)
        self.url_edit.setAcceptDrops(False)     # the whole window takes the drop instead
        self.setAcceptDrops(True)
        self.url_edit.setMaxLength(2**31 - 1)   # room for hundreds of file paths
        self._load_settings()

        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.start_job.connect(self.worker.run_job)
        self._handlers = {"progress": self._on_progress, "title": self._on_title,
                          "log": self._append_log, "finished": self._on_finished}
        self._pump_timer = QTimer(self)
        self._pump_timer.timeout.connect(self._drain_events)
        self._pump_timer.start(40)
        self.thread.start()

        self._check_tools()

    # ---------------------------------------------------------------- UI --
    def _build_ui(self):
        root = QWidget()
        lay = QVBoxLayout(root)

        # URL row
        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("Paste a YouTube, X or Instagram link…")
        self.url_edit.returnPressed.connect(self._add_job)
        paste_btn = QPushButton("Paste")
        paste_btn.clicked.connect(self._paste)
        convert_btn = QPushButton("Convert files…")
        convert_btn.clicked.connect(self._pick_files)
        url_row.addWidget(QLabel("Link:"))
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(paste_btn)
        url_row.addWidget(convert_btn)
        lay.addLayout(url_row)

        # Options
        opts = QGroupBox("Options")
        form = QFormLayout(opts)

        self.format_combo = QComboBox()
        self.format_combo.addItems(list(FORMATS.keys()))
        self.format_combo.currentTextChanged.connect(self._on_format_changed)
        self.quality_combo = QComboBox()
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(self.format_combo, 1)
        self.quality_label = QLabel("Quality:")
        fmt_row.addWidget(self.quality_label)
        fmt_row.addWidget(self.quality_combo, 1)
        form.addRow("Format:", fmt_row)

        # GIF-only options
        self.gif_box = QWidget()
        gif_row = QHBoxLayout(self.gif_box)
        gif_row.setContentsMargins(0, 0, 0, 0)
        self.gif_fps = QComboBox()
        self.gif_fps.addItems(GIF_FPS)
        self.gif_fps.setCurrentText("15 fps")
        self.gif_start = QDoubleSpinBox()
        self.gif_start.setRange(0, 36000)
        self.gif_start.setSuffix(" s")
        self.gif_start.setDecimals(1)
        self.gif_dur = QDoubleSpinBox()
        self.gif_dur.setRange(0, 600)
        self.gif_dur.setValue(10)
        self.gif_dur.setSuffix(" s")
        self.gif_dur.setDecimals(1)
        self.gif_dur.setSpecialValueText("Whole clip")
        self.gif_dur.setToolTip("0 = whole clip (long GIFs get very large)")
        gif_row.addWidget(QLabel("Frame rate:"))
        gif_row.addWidget(self.gif_fps)
        gif_row.addWidget(QLabel("Start at:"))
        gif_row.addWidget(self.gif_start)
        gif_row.addWidget(QLabel("Length:"))
        gif_row.addWidget(self.gif_dur)
        gif_row.addStretch(1)
        self.gif_label = QLabel("GIF:")
        form.addRow(self.gif_label, self.gif_box)

        # Output folder
        out_row = QHBoxLayout()
        self.out_edit = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        open_out = QPushButton("Open")
        open_out.clicked.connect(lambda: self._open_path(self.out_edit.text()))
        out_row.addWidget(self.out_edit, 1)
        out_row.addWidget(browse)
        out_row.addWidget(open_out)
        form.addRow("Save to:", out_row)

        # Advanced
        adv_row = QHBoxLayout()
        self.cookies_combo = QComboBox()
        self.cookies_combo.addItems(BROWSERS)
        self.cookies_combo.setToolTip(
            "Use your browser's login for posts that need sign-in\n"
            "(age-restricted YouTube videos, protected/sensitive X posts).")
        self.meta_check = QCheckBox("Embed title/artist metadata")
        self.meta_check.setChecked(True)
        adv_row.addWidget(QLabel("Sign-in cookies from:"))
        adv_row.addWidget(self.cookies_combo)
        adv_row.addSpacing(20)
        adv_row.addWidget(self.meta_check)
        adv_row.addStretch(1)
        form.addRow("Advanced:", adv_row)
        lay.addWidget(opts)

        # Buttons
        btn_row = QHBoxLayout()
        self.download_btn = QPushButton("⬇  Download")
        self.download_btn.setDefault(True)
        self.download_btn.setMinimumHeight(36)
        self.download_btn.clicked.connect(self._add_job)
        self.cancel_btn = QPushButton("Cancel current")
        self.cancel_btn.clicked.connect(self._cancel)
        self.cancel_btn.setEnabled(False)
        self.clear_btn = QPushButton("Clear finished")
        self.clear_btn.clicked.connect(self._clear_finished)
        self.uninstall_btn = QPushButton("Uninstall the app")
        self.uninstall_btn.clicked.connect(self._uninstall)
        btn_row.addWidget(self.download_btn, 2)
        btn_row.addWidget(self.cancel_btn, 1)
        btn_row.addWidget(self.clear_btn, 1)
        btn_row.addWidget(self.uninstall_btn, 1)
        lay.addLayout(btn_row)

        # Queue table + log
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Title / link", "Format", "Status", "Progress"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(COL_TITLE, QHeaderView.Stretch)
        hh.setSectionResizeMode(COL_FORMAT, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(COL_STATUS, QHeaderView.Interactive)
        hh.setSectionResizeMode(COL_PROGRESS, QHeaderView.Fixed)
        self.table.setColumnWidth(COL_STATUS, 260)
        self.table.setColumnWidth(COL_PROGRESS, 140)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.table.setToolTip("Double-click a finished download to show it in its folder")

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setPlaceholderText("Log")

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.log_view)
        split.setSizes([360, 140])
        lay.addWidget(split, 1)

        self.footer = QLabel()
        self.footer.setStyleSheet("color: gray;")
        lay.addWidget(self.footer)

        self.setCentralWidget(root)
        self._on_format_changed(self.format_combo.currentText())

    # ----------------------------------------------------------- settings --
    def _load_settings(self):
        s = self.settings
        self.out_edit.setText(s.value("out_dir", default_download_dir()))
        fmt = s.value("format", "MP4 (video)")
        if fmt in FORMATS:
            self.format_combo.setCurrentText(fmt)
        q = s.value("quality", "")
        if q and self.quality_combo.findText(q) >= 0:
            self.quality_combo.setCurrentText(q)
        cb = s.value("cookies", "None")
        if self.cookies_combo.findText(cb) >= 0:
            self.cookies_combo.setCurrentText(cb)

    def _save_settings(self):
        s = self.settings
        s.setValue("out_dir", self.out_edit.text())
        fmt, quality = self._picks[False] if self.converting else (
            self.format_combo.currentText(), self.quality_combo.currentText())
        s.setValue("format", fmt)       # the download choices, never the converter's
        s.setValue("quality", quality)
        s.setValue("cookies", self.cookies_combo.currentText())

    def _uninstall(self):
        from .uninstall import install_root, looks_like_install, schedule_removal
        root = install_root()
        if not looks_like_install(root):
            QMessageBox.warning(self, "Uninstall",
                                f"Can't uninstall automatically from:\n{root}\n\nDelete that folder yourself.")
            return
        ans = QMessageBox.question(
            self, "Uninstall Rare Grabber",
            "This closes the app and deletes it from your computer:\n\n"
            f"{root}\n\nYour downloaded files are NOT deleted. Continue?",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if ans != QMessageBox.Yes:
            return
        if self.worker.current:
            self.worker.current.cancel()
        self.queue.clear()
        try:
            schedule_removal(root)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Uninstall failed", str(e))
            return
        self._uninstalling = True
        from . import users
        users.bye()                     # ACTIVE USERS: this computer stops counting
        self.settings.clear()
        self.settings.sync()
        # close (kit skin plays its goodbye), then make sure the process really ends so the
        # removal script can delete the files (a stuck thread must not keep it alive)
        for w in QApplication.topLevelWidgets():
            if w is not self:
                w.hide()
        self.close()
        QTimer.singleShot(1500, lambda: os._exit(0))

    def closeEvent(self, ev):
        if not getattr(self, "_uninstalling", False):
            self._save_settings()
        if self.worker.current:
            self.worker.current.cancel()
        self.thread.quit()
        if not self.thread.wait(3000):
            # a network call can't be interrupted: the thread object must outlive the window,
            # or Qt aborts the whole app ("QThread: Destroyed while thread is still running")
            self.thread.setParent(None)
            LINGERING.append((self.thread, self.worker))
        super().closeEvent(ev)

    # ------------------------------------------------------------ helpers --
    def _drain_events(self):
        for _ in range(200):
            try:
                name, args = self.worker.events.get_nowait()
            except queue.Empty:
                return
            try:
                self._handlers[name](*args)
            except Exception:  # noqa: BLE001  one bad event must not lose the next ones
                traceback.print_exc()

    def _check_tools(self):
        ff = find_ffmpeg()
        dn = find_js_runtime()
        bits = [f"ffmpeg: {'found' if ff else 'MISSING'}",
                f"JS runtime: {dn[0] if dn else 'missing, some YouTube formats may be unavailable'}"]
        self.footer.setText("   ·   ".join(bits) + "   ·   Only download content you have the rights to.")
        if not ff:
            QMessageBox.warning(self, "ffmpeg missing",
                                "ffmpeg was not found. MP3/GIF conversion and HD video merging need it.\n\n"
                                "Run:  pip install imageio-ffmpeg   or install ffmpeg from ffmpeg.org.")

    def _on_format_changed(self, text: str):
        ext = CONVERT_FORMATS.get(text, "mp4")
        self.quality_combo.clear()
        self.quality_combo.addItems(convert_qualities(ext) if self.converting else qualities_for(ext))
        self.quality_label.setText("Width:" if ext == "gif" else "Quality:")
        is_gif = ext == "gif"
        self.gif_box.setVisible(is_gif)
        self.gif_label.setVisible(is_gif)
        self.meta_check.setEnabled(ext not in ("gif", "wav"))
        if ext in VIDEO_TARGETS:         # sensible start; the user picks
            self.quality_combo.setCurrentText(ORIGINAL if self.converting else "1080p")
        elif ext in ("mp3", "m4a", "ogg"):
            self.quality_combo.setCurrentText("256 kbps" if ext == "m4a" else "192 kbps")
        elif ext == "gif":
            self.quality_combo.setCurrentText("480 px")

    def _paste(self):
        self._take(QGuiApplication.clipboard().mimeData())

    def _take(self, mime):
        """Pasted or dropped: files (copied in the file manager) or a link, into the link field."""
        files = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        self.url_edit.setText(files_text(files) if files else mime.text().strip())
        self.url_edit.setFocus()

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() or ev.mimeData().hasText():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        self._take(ev.mimeData())
        ev.acceptProposedAction()

    def _pick_files(self):
        kinds = " ".join(f"*.{e}" for e in INPUT_EXTS)
        files, _ = QFileDialog.getOpenFileNames(self, "Choose files to convert", self.out_edit.text(),
                                                f"Video, audio, GIF ({kinds});;All files (*)")
        if files:
            self.url_edit.setText(files_text(files))

    def _on_source_changed(self, text: str):
        self._set_mode(self._mode_for(text))

    def _mode_for(self, text: str) -> bool:
        """Files in the link field: the window converts. A link (or nothing): it downloads."""
        return bool(local_files(text))

    def _set_mode(self, converting: bool):
        """Each mode keeps its own format and quality."""
        if converting == self.converting:
            return
        self._picks[self.converting] = (self.format_combo.currentText(), self.quality_combo.currentText())
        self.converting = converting
        fmt, quality = self._picks.get(converting, (self.format_combo.currentText(), ""))
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        self.format_combo.addItems(list(CONVERT_FORMATS if converting else FORMATS))
        self.format_combo.setCurrentText(fmt)
        self.format_combo.blockSignals(False)
        self._on_format_changed(self.format_combo.currentText())
        if quality:
            self.quality_combo.setCurrentText(quality)
        self._show_mode()

    def _show_mode(self):
        self.download_btn.setText("Convert" if self.converting else "⬇  Download")

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Choose download folder", self.out_edit.text())
        if d:
            self.out_edit.setText(d)

    def _open_path(self, path: str):
        if path and os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _reveal(self, path: str):
        if not os.path.exists(path):
            return
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        elif os.name == "nt":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            self._open_path(os.path.dirname(path))

    def _append_log(self, msg: str):
        self.log_view.appendPlainText(msg.rstrip())

    # -------------------------------------------------------------- queue --
    def _new_jobs(self, sources: list[str]) -> list[Job] | list[ConvertJob]:
        """One job per link or file, with the choices on screen."""
        common = dict(
            ext=CONVERT_FORMATS[self.format_combo.currentText()],
            quality=self.quality_combo.currentText(),
            out_dir=self.out_edit.text().strip() or default_download_dir(),
            gif_fps=int(self.gif_fps.currentText().split()[0]),
            gif_start=self.gif_start.value(),
            gif_duration=self.gif_dur.value(),
        )
        if self.converting:
            return [ConvertJob(path=path, **common) for path in sources]
        return [Job(url=url, cookies_browser=self.cookies_combo.currentText(),
                    embed_metadata=self.meta_check.isChecked(), **common) for url in sources]

    def _add_job(self):
        raw = self.url_edit.text().strip()
        self._on_source_changed(raw)            # a file may have gone since it was picked
        sources = local_files(raw) or raw.split()
        if not sources:
            QMessageBox.information(self, "No link", "Paste a YouTube, X or Instagram link first.")
            return
        bad = [s for s in sources if not s.lower().startswith(("http://", "https://"))]
        if bad and not self.converting:
            QMessageBox.warning(self, "Invalid link", f"This doesn't look like a web link or a file:\n{bad[0]}")
            return
        fmt_text = self.format_combo.currentText()
        for job in self._new_jobs(sources):
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, COL_TITLE, QTableWidgetItem(job.source))
            self.table.setItem(row, COL_FORMAT, QTableWidgetItem(f"{fmt_text.split()[0]} · {job.quality}"))
            self.table.setItem(row, COL_STATUS, QTableWidgetItem("Queued"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            self.table.setCellWidget(row, COL_PROGRESS, bar)
            self.queue.append((row, job))
        self.url_edit.clear()
        self._save_settings()
        self._pump()

    def _pump(self):
        if self.busy or not self.queue:
            return
        row, job = self.queue.pop(0)
        self.running_job = job
        self.busy = True
        self.cancel_btn.setEnabled(True)
        self.table.item(row, COL_STATUS).setText("Starting…")
        self._append_log(f"\n=== {job.source}  →  {job.ext.upper()} ({job.quality})")
        self.worker.stop.clear()
        self.start_job.emit(row, job)

    def _cancel(self):
        self.worker.stop.set()
        if self.worker.current:
            self.worker.current.cancel()
            self._append_log("Cancelling…")

    def _clear_finished(self):
        if self.busy or self.queue:
            QMessageBox.information(self, "Busy", "Wait for the queue to finish before clearing.")
            return
        self.table.setRowCount(0)
        self.results.clear()

    @Slot(int, float, str)
    def _on_progress(self, row, pct, text):
        bar: QProgressBar = self.table.cellWidget(row, COL_PROGRESS)
        if bar is None:
            return
        if pct < 0:
            bar.setRange(0, 0)  # busy indicator
        else:
            bar.setRange(0, 100)
            bar.setValue(int(pct))
        self.table.item(row, COL_STATUS).setText(text)

    @Slot(int, str)
    def _on_title(self, row, title):
        it = self.table.item(row, COL_TITLE)
        if it:
            it.setToolTip(it.text())
            it.setText(title)

    @Slot(int, bool, str)
    def _on_finished(self, row, ok, info):
        bar: QProgressBar = self.table.cellWidget(row, COL_PROGRESS)
        if bar:
            bar.setRange(0, 100)
            bar.setValue(100 if ok else 0)
        item = self.table.item(row, COL_STATUS)
        if ok:
            self.results[row] = info
            item.setText(f"✔ Saved: {os.path.basename(info)}")
            item.setToolTip(info)
            self._append_log(f"Saved to {info}")
        else:
            item.setText(f"✖ {info.splitlines()[0][:200] if info else 'Failed'}")
            item.setToolTip(info)
            if info != "Cancelled":
                self._append_log(f"Failed: {info}")
        self.busy = False
        self.cancel_btn.setEnabled(bool(self.queue))
        self._pump()

    def _on_row_double_clicked(self, row, _col):
        path = self.results.get(row)
        if path:
            self._reveal(path)


CURSOR_HEIGHT = 24          # logical pixels: the size of the artist's own 32 px .cur


def make_cursor(app) -> QCursor | None:
    """The artist's pixel leek. Its tip, the top-left corner, is the hot spot."""
    src = QPixmap(os.path.join(os.path.dirname(__file__), "cursor.png"))
    if src.isNull():
        return None
    dpr = app.devicePixelRatio()
    height = CURSOR_HEIGHT / ui_scale()          # same on-screen size when the UI is scaled down
    pm = src.scaledToHeight(round(height * dpr), Qt.FastTransformation)   # pixel art: keep hard pixels
    pm.setDevicePixelRatio(dpr)
    return QCursor(pm, 0, 0)


KIT_SCALE = 0.65  # the default design shows at 65% of its drawn size: small, like a tamagotchi
OTHER_SKINS = ("--classic", "--kitty", "--chrome", "--aero", "--y2k", "--cartoon", "--wig")


def ui_scale() -> float:
    try:
        return float(os.environ.get("QT_SCALE_FACTOR", "1")) or 1.0
    except ValueError:
        return 1.0


SIZES = (70, 75, 80, 85, 90, 95, 100)   # the size slider's notches, in % of the default size


def app_size() -> int:
    """The size picked in Settings (100 = the designed size, smaller only)."""
    try:
        v = int(QSettings("VeryRareGrabber", "VeryRareGrabber").value("ui/size", 100))
    except (TypeError, ValueError):
        v = 100
    return min(SIZES, key=lambda n: abs(n - v))


def relaunch_command() -> tuple[list[str], dict]:
    """The command (and environment) that starts this app again, as it was started."""
    from .updater import child_env
    env = child_env()
    if getattr(sys, "frozen", False):
        return [sys.executable, *sys.argv[1:]], env
    return [sys.executable, "-m", "media_downloader", *sys.argv[1:]], env


def set_kit_scale(argv) -> None:
    """Shrink the whole kit window (art, text, popups) in one go, to the size picked in
    Settings; --big keeps the full size. Always worked out here: an older copy that restarted
    this one (after an update, say) may have passed its own scale down."""
    if not any(a in argv for a in OTHER_SKINS) and "--big" not in argv:
        os.environ["QT_SCALE_FACTOR"] = str(round(KIT_SCALE * app_size() / 100, 4))
        os.environ["VRG_SCALE_SET"] = "1"   # ours: a relaunch recomputes it


LINGERING: list = []   # worker threads still finishing a network call after their window closed


def exit_code(code: int) -> None:
    """Leave the app. If a worker is still stuck in a network call, end the process at once
    instead of letting Python's shutdown destroy the running thread (which aborts)."""
    if any(t.isRunning() for t, _w in LINGERING):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    sys.exit(code)


_MUTEX = None


def hold_running_mutex():
    """Windows: a named mutex held while the app is open, so the Setup / uninstaller started
    by the Update and Uninstall buttons can wait for it to close instead of killing it."""
    global _MUTEX
    if os.name == "nt" and _MUTEX is None:
        try:
            import ctypes
            _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "VeryRareGrabberRunning")
        except Exception:  # noqa: BLE001
            pass


def main():
    if "--unregister" in sys.argv:      # run by the Windows uninstaller: ACTIVE USERS - 1
        from .users import bye
        bye()
        return
    from .elevation import drop_admin_or_continue
    if drop_admin_or_continue():        # started as admin: reopen as the normal user
        return
    hold_running_mutex()
    set_kit_scale(sys.argv)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Rare Grabber")
    icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    cursor = make_cursor(app)
    if cursor is not None:
        app.setOverrideCursor(cursor)  # the leek pointer everywhere in the app
    if "--classic" in sys.argv:
        w = MainWindow()
        w.show()
    else:
        from .skin_kit import KitWindow, launch
        w = launch(app, KitWindow)
    if os.environ.get("VRG_SELFTEST"):  # CI: check the packaged app, then quit
        QTimer.singleShot(1500, lambda: _selftest(w, os.environ["VRG_SELFTEST"]))
    exit_code(app.exec())


def _selftest(win, out_path: str):
    """Used by the build workflow on the packaged app: the window drew, and the bundled
    tools run with everything the formats need. Writes a JSON report and exits."""
    import json
    report = {"window": bool(win.isVisible() and not win.grab().isNull())}
    try:
        import yt_dlp  # noqa: F401
        report["yt_dlp"] = True
    except Exception as e:  # noqa: BLE001
        report["yt_dlp"] = repr(e)
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
    ff, rt = find_ffmpeg(), find_js_runtime()
    report["ffmpeg"], report["js"] = ff, rt
    try:
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True,
                             timeout=30, **flags).stdout
        report["encoders"] = {e: (f" {e} " in enc) for e in
                              ("libx264", "libmp3lame", "aac", "libopus", "libvpx-vp9", "gif",
                               "pcm_s16le", "flac", "png")}
        dec = subprocess.run([ff, "-hide_banner", "-decoders"], capture_output=True, text=True,
                             timeout=30, **flags).stdout
        # ffmpeg's own av1 decoder needs a graphics card; macOS has libaom
        report["av1"] = any(f" {d} " in dec for d in ("libdav1d", "libaom-av1"))
        prot = subprocess.run([ff, "-hide_banner", "-protocols"], capture_output=True, text=True,
                              timeout=30, **flags).stdout
        report["https"] = "https" in prot.split()
    except Exception as e:  # noqa: BLE001
        report["encoders"] = repr(e)
    try:   # YouTube's challenge solver scripts are bundled
        from yt_dlp_ejs.yt.solver import core, lib
        report["ejs"] = len(core()) > 1000 and len(lib()) > 1000
    except Exception as e:  # noqa: BLE001
        report["ejs"] = repr(e)
    try:   # the bundled JS runtime really runs JavaScript
        import tempfile
        js = os.path.join(tempfile.mkdtemp(), "t.js")
        with open(js, "w") as f:
            f.write("console.log(6 * 7)")
        args = [rt[1], "--script", js] if rt[0] == "quickjs" else [rt[1], "run", js]
        out = subprocess.run(args, capture_output=True, text=True, timeout=60, **flags).stdout
        report["js_ok"] = out.strip() == "42"
    except Exception as e:  # noqa: BLE001
        report["js_ok"] = repr(e)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    os._exit(0)
