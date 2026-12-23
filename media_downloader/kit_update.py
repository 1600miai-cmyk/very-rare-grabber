"""The Update button: check, download, install, and the greeting after an update."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton

from . import sound


class Updates:
    """KitWindow's self-update."""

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
        self._center_popup(d)
        if d.exec() == QDialog.Accepted:
            self._download_update(info)

    def _download_update(self, info):
        from . import updater
        if self.busy or self.queue:         # a download started while the popup was open
            return self._set_status("Finish the downloads first", state="error")
        self._updating = True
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
                self._updating = False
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
                self._updating = False
                self.update_btn.setEnabled(True)
                self.download_btn.setEnabled(True)
                return self._set_status(str(e).splitlines()[0], state="error")
            self._set_status("Updated! Restarting", state="idle")
            self._uninstalling = True          # no settings save / close questions
            QTimer.singleShot(400, self.close)
            # the swap script waits for this process: make sure it really ends
            QTimer.singleShot(2500, lambda: os._exit(0))

        self._run_bg(fetch, fetched)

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
