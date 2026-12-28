"""Drive the skinned window end to end: paste link, pick MP3, click Download, wait for the file."""
import os
import time

import pytest

pytest.importorskip("PySide6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402


@pytest.mark.parametrize("fmt", ["MP4 (video)", "MP3 (audio)", "GIF (animated)"])
def test_skinned_window_download(server, tmp_path, fmt):
    app = QApplication.instance() or QApplication([])
    from media_downloader.skin_kit import KitWindow as Win
    w = Win()
    _reset(w.settings)
    w.show()
    w.out_edit.setText(str(tmp_path))
    w.format_combo.setCurrentText(fmt)
    w.url_edit.setText(server)
    w.download_btn.click()
    deadline = time.time() + 60
    while (w.busy or w.queue) and time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    status = w.table.item(0, 2).text()
    w.close()
    _reset(w.settings)  # after close(), which saves settings
    assert status.startswith("✔"), status
    ext = {"MP3": ".mp3", "GIF": ".gif", "MP4": ".mp4"}[fmt.split()[0]]
    assert any(f.endswith(ext) for f in os.listdir(tmp_path))


def test_leek_cursor():
    app = QApplication.instance() or QApplication([])
    from media_downloader.gui import make_cursor
    c = make_cursor(app)
    assert c is not None
    assert c.pixmap().height() >= 24
    assert (c.hotSpot().x(), c.hotSpot().y()) == (0, 0)     # tip of the leek, as in the .cur


def _reset(settings):
    """Empty the app's settings value by value. QSettings.clear() deletes the Windows registry
    key itself, and other QSettings objects still open on it then fail with AccessError."""
    for k in settings.allKeys():
        settings.remove(k)
    settings.sync()


def _kit(app):
    from media_downloader.skin_kit import KitWindow
    w = KitWindow()
    _reset(w.settings)
    w.show()
    app.processEvents()
    return w


def _wait(app, cond, secs=60):
    deadline = time.time() + secs
    while not cond() and time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()


def _done(w, app, secs=60):
    _wait(app, lambda: not (w.busy or w.queue), secs)
    w._skip_close_confirm = True
    w.close()
    _reset(w.settings)


def test_kit_idle_and_inline_errors():
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    assert w.url_edit.text() == ""
    assert w.name_label.text() == "Ready"
    assert not w.cancel_btn.isEnabled()
    w.download_btn.click()                       # empty link: inline error, no dialog
    assert w.name_label.property("state") == "error"
    assert w.url_edit.property("error") is True
    w.url_edit.setText("youtu.be/abc")
    w.url_edit.returnPressed.emit()
    assert "http" in w.name_label.text()
    assert not w.busy and not w.queue
    w.url_edit.insert("x")                       # typing clears the error
    assert not w.url_edit.property("error")
    _done(w, app)


def test_kit_running_then_done(server, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from media_downloader import sound
    played = []
    monkeypatch.setattr(sound, "play", lambda name: played.append(name))
    w = _kit(app)
    bumps = []
    real_bump = w._bump_stats
    w._bump_stats = lambda n: (bumps.append(n), real_bump(n))
    w._test_bumps = bumps
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText(server)
    try:
        _kit_running_then_done(app, w, server, played)
    finally:
        _done(w, app)                            # never leave a running worker behind


def _kit_running_then_done(app, w, server, played):
    from media_downloader import sound
    w.download_btn.click()
    assert w.busy and w.cancel_btn.isEnabled()
    if w.busy:                                   # (a very fast machine may already be done)
        w.url_edit.setText(server)               # same link again: refused while running
        w.download_btn.click()
        if w.busy:
            assert "already" in w.name_label.text().lower()
    assert len(w.queue) == 0
    _wait(app, lambda: not w.busy)
    assert w.name_label.text() == "COMPLETED !", w.name_label.text()
    assert w.name_label.property("state") == "done"
    assert w.bar.value() == 100
    from PySide6.QtCore import QSettings
    fresh = QSettings("VeryRareGrabber", "VeryRareGrabber").value("stats/count", 0)
    assert int(w.settings.value("stats/count", 0)) == 1, (w._test_bumps, fresh, w.settings.allKeys(),
                                                          w.settings.status())
    assert played == ["download", "complete"]     # disc on start, chime when it's done
    assert os.path.isfile(os.path.join(sound.HERE, "complete.wav"))


def test_kit_cancel(server, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText(server.replace("/clip.mp4", "/slow/clip.mp4"))   # slow: Cancel lands mid-way
    w.download_btn.click()
    _wait(app, lambda: w.worker.current is not None, 20)
    w.cancel_btn.click()
    _wait(app, lambda: not w.busy)
    assert w.name_label.text() == "Cancelled"
    assert not w.cancel_btn.isEnabled()
    _done(w, app)


def test_kit_download_error(server, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText(server.replace("clip.mp4", "missing.mp4"))
    w.download_btn.click()
    _wait(app, lambda: not w.busy)
    assert w.name_label.property("state") == "error"
    assert w.name_label.text() and w.name_label.text() != "Ready"
    _done(w, app)


def test_kit_window_shape():
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    assert (w.width(), w.height()) == (720, 720)
    img = w.grab().toImage()
    assert img.pixelColor(0, 0).alpha() == 0           # transparent corners
    for b in (w.min_btn, w.close_btn, w.info_btn, w.stats_btn, w.download_btn, w.uninstall_btn):
        assert img.pixelColor(b.geometry().center()).alpha() == 255
    _done(w, app)


def test_kit_display_shows_thumbnail_only_while_downloading(server, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.url_edit.setText(server)                    # pasting alone keeps the display black
    _wait(app, lambda: False, 1.5)
    assert w.canvas.video is None
    w._start_preview(server)                      # what a starting download does
    _wait(app, lambda: w.canvas.video is not None, 30)
    first = w.canvas.video
    assert first is not None
    w.out_edit.setText(str(tmp_path))             # a real download: black again once it ends
    w.download_btn.click()
    _wait(app, lambda: not w.busy)
    _wait(app, lambda: False, 0.5)
    assert w.name_label.text() == "COMPLETED !"
    assert w.canvas.video is None
    _done(w, app)


def test_kit_launch_shows_finished_window_then_powers_on_screen():
    app = QApplication.instance() or QApplication([])
    from media_downloader.kit_screen import CRTPowerOn
    from media_downloader.skin_kit import KitWindow, launch
    w = launch(app, KitWindow)
    import sys
    assert "yt_dlp" in sys.modules            # engine was ready before the window appeared
    assert w.isVisible()
    assert w.canvas.findChildren(CRTPowerOn)  # the display is switching on
    _wait(app, lambda: not w.canvas.findChildren(CRTPowerOn), 3)
    assert not w.canvas.findChildren(CRTPowerOn)
    _done(w, app)


def test_kit_status_while_downloading(server, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText(server)
    w.download_btn.click()
    assert w.name_label.isHidden() and not w.bar.faded    # no text: only the bar fills
    _wait(app, lambda: not w.busy)
    _done(w, app)


def test_kit_goodbye_animation_shape():
    from media_downloader.kit_motion import Goodbye
    seq = [Goodbye.scale_at(t / 50) for t in range(51)]
    assert seq[0] == 1.0 and seq[-1] == 0.0       # full size to gone, no fade
    assert 1.0 < max(seq) < 1.05                  # eases back a hair first
    assert all(b <= a + 1e-9 for a, b in zip(seq[17:], seq[18:]))   # then one smooth shrink


def test_kit_hello_animation_shape():
    from media_downloader.kit_motion import Hello
    seq = [Hello.scale_at(t / 50) for t in range(51)]
    assert seq[0] == 0.0 and abs(seq[-1] - 1.0) < 1e-9   # grows from nothing to full size
    assert 1.0 < max(seq) < 1.05                         # a soft spring, then settles


def test_kit_update_button(monkeypatch):
    app = QApplication.instance() or QApplication([])
    from media_downloader import updater
    w = _kit(app)
    monkeypatch.setattr(updater, "check", lambda: None)
    w.update_btn.click()
    _wait(app, lambda: w.update_btn.isEnabled(), 5)
    assert w.name_label.text().startswith("Up to date")

    def offline():
        raise updater.UpdateError("No internet connection")
    monkeypatch.setattr(updater, "check", offline)
    w.update_btn.click()
    _wait(app, lambda: w.update_btn.isEnabled(), 5)
    assert w.name_label.text() == "No internet connection"
    assert w.name_label.property("state") == "error"
    _done(w, app)


def test_download_sound(monkeypatch):
    from media_downloader import sound
    assert os.path.isfile(os.path.join(sound.HERE, "download.wav"))
    calls = []
    monkeypatch.setattr(sound, "play", lambda name: calls.append(name))
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.url_edit.setText("")
    w.download_btn.click()                 # refused: no sound
    assert calls == []
    w.url_edit.setText("http://127.0.0.1:9/nothing")
    w.download_btn.click()
    assert calls == ["download"]
    _done(w, app)


def test_kit_download_button_pink(server, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    b = w.download_btn
    w.url_edit.setText("")
    b.click()                                      # refused: not held
    assert not b._held
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText(server)
    b.click()
    assert b._held
    _wait(app, lambda: b._pink > 0.99, 2)
    _wait(app, lambda: not w.busy)
    assert not b._held
    _wait(app, lambda: b._pink < 0.01, 3)   # faded back to blue
    assert b._pink < 0.01
    _done(w, app)


def test_kit_secret_saturn_movie():
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    assert w.download_btn.isVisible()
    w.url_edit.setText("saturn")
    w.url_edit.textEdited.emit("saturn")
    _wait(app, lambda: w.canvas.movie is not None and w.canvas.movie.width() > 4, 15)
    assert w._secret and w._secret_x.isVisible()
    assert not w.download_btn.isVisible() and not w.url_edit.isVisible()
    assert w.canvas.movie.width() > 4                  # real frames arrive
    assert w._secret_vol.isVisible()
    w._secret_vol.set_value(0.5)
    assert abs(w._player.volume - 0.5) < 1e-6
    w._secret_vol.set_value(1.0)
    w._secret_x.click()
    _wait(app, lambda: w.download_btn.isVisible(), 5)
    assert not w._secret and w.canvas.movie is None and not w._secret_x.isVisible()
    assert not w._secret_vol.isVisible()
    _done(w, app)


def test_kit_info_button():
    app = QApplication.instance() or QApplication([])
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog, QLabel
    w = _kit(app)
    assert w.info_btn.toolTip() == "About"
    w.settings.setValue("stats/count", 3)
    w.settings.setValue("stats/bytes", 2_500_000)
    seen = {}

    def look():
        for d in app.topLevelWidgets():
            if isinstance(d, QDialog) and d.isVisible():
                seen["text"] = [lab.text() for lab in d.findChildren(QLabel)]
                d.accept()
    QTimer.singleShot(200, look)
    w._show_info()
    text = " ".join(seen["text"])
    assert "very-rare-grabber" in text and "MADE BY VERY RARE" in text and "2027" in text
    assert "3" in seen["text"] and "2.5 MB" in seen["text"]
    _reset(w.settings)
    w.close()


def test_kit_greets_after_update(monkeypatch):
    app = QApplication.instance() or QApplication([])
    from media_downloader import sound
    played = []
    monkeypatch.setattr(sound, "play", lambda name: played.append(name))
    w = _kit(app)
    assert not w.greet_after_update()                       # normal start: nothing
    w.settings.setValue("update/from", "v0.9.0 build 1")
    w.settings.setValue("ui/size", 85)
    w.settings.setValue("ui/theme", "TETO")
    assert w.greet_after_update() and played == ["download"]
    assert w.name_label.text().startswith("UPDATED !")
    from media_downloader.updater import current_label
    card = w.updated_card
    texts = [lab.text() for lab in card.findChildren(QLabel)]
    assert card.isVisible() and "UPDATED !" in texts and current_label() in texts and "THANK YOU" in texts
    btn = card.findChild(QPushButton, "cardButton")
    assert btn.text() == "START DOWNLOADING"
    btn.click()
    app.processEvents()
    assert not card.isVisible()
    assert int(w.settings.value("ui/size")) == 85 and w.settings.value("ui/theme") == "TETO"  # kept
    assert w.settings.value("update/from", "") == ""        # only once
    from media_downloader.updater import current_label
    w.settings.setValue("update/from", current_label())    # same version: update failed
    assert not w.greet_after_update() and played == ["download", "click"]   # press = its button
    _reset(w.settings)
    w.close()


def test_kit_settings_size_and_theme(monkeypatch):
    app = QApplication.instance() or QApplication([])
    from media_downloader.skin_kit import KitWindow
    from media_downloader.gui import SIZES, app_size, relaunch_command
    monkeypatch.setenv("VRG_NO_RELAUNCH", "1")
    w = _kit(app)
    assert w.stats_btn.toolTip() == "Settings"
    w._settings_nonmodal = True
    w._show_settings()
    d, slider, theme = w._settings_dialog
    assert SIZES[slider.value()] == 100 and slider.maximum() == len(SIZES) - 1   # 100 is the top
    assert SIZES[0] == 70 and theme.findText("TETO") >= 0
    assert not w._settings_apply.isEnabled()
    d.accept()                                     # nothing changed: no restart
    assert not hasattr(w, "_relaunched")
    w._show_settings()
    d, slider, theme = w._settings_dialog
    theme.setCurrentText("TETO")
    assert w._settings_apply.isEnabled()           # a new theme can be applied too
    d.accept()                                     # OK with a new theme: restart in it
    assert w.settings.value("ui/theme") == "TETO" and w._relaunched
    del w._relaunched
    w.settings.setValue("ui/theme", "Default")
    w.show()
    w._show_settings()
    d, slider, theme = w._settings_dialog
    slider.setValue(0)
    assert w._settings_apply.isEnabled()
    w._settings_apply.click()                       # APPLY: restart at the new size, Settings open again
    app.processEvents()
    assert app_size() == 70 and w._relaunched      # restarts at the new size
    assert w._relaunched[1]["VRG_REOPEN_SETTINGS"] == "1" and w._relaunched[1]["VRG_HANDOFF"]
    assert w.settings.value("ui/center")
    w2 = KitWindow()                                # the new copy: bigger popups
    assert abs(w2._pop_k - 100 / 70) < 1e-6
    w2._settings_nonmodal = True
    w2._show_settings()
    assert w2._settings_dialog[0].width() >= 340 * 1.4
    w2._settings_dialog[0].reject()
    w2.close()
    monkeypatch.setenv("VRG_SCALE_SET", "1")
    monkeypatch.setenv("QT_SCALE_FACTOR", "0.65")
    _cmd, env = relaunch_command()
    assert "QT_SCALE_FACTOR" not in env            # the new copy picks its own scale
    _reset(w.settings)
    w.close()


def test_kit_welcome_once():
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    assert w.welcome_if_first()
    assert w.welcome.isVisible() and "THANK YOU" in [lab.text() for lab in w.welcome.findChildren(QLabel)]
    assert not w.welcome_if_first()               # only the very first start
    _reset(w.settings)
    w.close()


def test_swoop_curve():
    from media_downloader.kit_motion import Swoop
    assert Swoop.state_at(0, False) == (1.0, 0.0)
    k, dy = Swoop.state_at(1, False)
    assert k == 0 and dy == Swoop.DROP                   # shrinks away, down toward the taskbar
    k, dy = Swoop.state_at(1, True)
    assert abs(k - 1) < 1e-9 and abs(dy) < 1e-9          # restore lands back in place


def test_kit_scale_ignores_inherited(monkeypatch):
    from PySide6.QtCore import QSettings
    from media_downloader import gui
    s = QSettings("VeryRareGrabber", "VeryRareGrabber")
    s.setValue("ui/size", 70)
    monkeypatch.setenv("QT_SCALE_FACTOR", "0.65")      # left by the copy that restarted us
    monkeypatch.setattr(gui.os, "environ", dict(gui.os.environ))
    gui.set_kit_scale(["app"])
    assert abs(float(gui.os.environ["QT_SCALE_FACTOR"]) - 0.65 * 0.7) < 1e-3
    s.remove("ui/size")
    s.sync()


def test_kit_popups_close_on_outside_click():
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    d, _lay = w._popup("Info")
    assert d.windowFlags() & Qt.Popup                 # Qt closes it on any click outside
    w.close()


@pytest.mark.parametrize("theme", ["Default", "TETO", "OLED"])
def test_kit_themes_work(theme, server, tmp_path, monkeypatch):
    """Each theme builds from its own art, its display outline fits its shell, and a real
    download runs through to COMPLETED !"""
    app = QApplication.instance() or QApplication([])
    from media_downloader import kit_theme, skin_kit
    monkeypatch.setattr(skin_kit.KitWindow, "theme_override", theme)
    w = _kit(app)
    try:
        assert w.theme == theme and kit_theme.THEME == theme
        assert kit_theme.ART_DIR.endswith(theme.lower()) or theme == "Default"
        assert kit_theme.EATING.startswith(kit_theme.THEME_NAMES[theme])
        box = kit_theme.SCREEN.boundingRect()
        assert 85 < box.left() < 130 and 160 < box.top() < 200 and 590 < box.right() < 650
        for b in (w.min_btn, w.close_btn, w.info_btn, w.stats_btn):
            assert not b._pm.isNull()
        img = w.grab().toImage()
        assert img.pixelColor(360, 360).alpha() == 255          # display drawn inside the mouth
        assert img.pixelColor(2, 2).alpha() == 0                # see-through outside the head
        w.out_edit.setText(str(tmp_path))
        w.url_edit.setText(server)
        w.download_btn.click()
        _wait(app, lambda: not w.busy)
        assert w.name_label.text() == kit_theme.DONE
    finally:
        kit_theme.set_theme("Default")
        _reset(w.settings)
        w.close()


def test_close_while_worker_stuck_does_not_abort(monkeypatch, tmp_path):
    """A download stuck in a network call when the window closes: the app must not abort."""
    import gc
    import threading
    app = QApplication.instance() or QApplication([])
    from media_downloader import core, gui
    release = threading.Event()
    monkeypatch.setattr(core.Downloader, "run", lambda self: release.wait(10) or "")
    w = _kit(app)
    w.out_edit.setText(str(tmp_path))
    w.url_edit.setText("http://127.0.0.1:9/video")
    w.download_btn.click()
    _wait(app, lambda: w.worker.current is not None, 10)
    w._skip_close_confirm = True
    w.close()                                    # worker can't stop within 3 s
    assert any(t is w.thread for t, _ in gui.LINGERING)
    del w
    gc.collect()                                 # the window goes; the thread object stays
    app.processEvents()
    release.set()
    t, _ = gui.LINGERING[-1]
    assert t.wait(5000)


def test_closing_the_window_ends_the_app():
    """The closing motion hides the window before it closes: the app must still end, not stay
    in memory without a window."""
    from PySide6.QtCore import QTimer
    from media_downloader.kit_motion import Goodbye
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w._goodbye = Goodbye(w, w._finish_close)
    still_open = 9
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(lambda: app.exit(still_open))
    guard.start(8000)
    assert app.exec() == 0
    guard.stop()
    assert not w.isVisible() and not w.thread.isRunning()


def test_kit_card_stays_above_hovered_buttons():
    """The UPDATED / thank-you card stays on top when a button under it grows on hover."""
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    card = w._crt_card((("UPDATED !", "done"), ("v9", "")), "START DOWNLOADING")
    w.download_btn._hover_to(1.0)
    app.processEvents()
    kids = w.canvas.children()
    assert kids.index(card) > kids.index(w.download_btn)
    from media_downloader.kit_theme import SCREEN
    c = SCREEN.boundingRect().center()
    assert abs(card.geometry().center().x() - c.x()) <= 2 and abs(card.geometry().center().y() - c.y()) <= 2
    _done(w, app)


def test_kit_popups_have_round_see_through_corners():
    """Popups paint their own rounded panel on a see-through window: no square black corners."""
    from PySide6.QtCore import Qt
    from media_downloader.kit_widgets import KitPopup
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    d, _lay = w._popup("Info")
    assert isinstance(d, KitPopup) and d.testAttribute(Qt.WA_TranslucentBackground)
    d.resize(200, 120)
    img = d.grab().toImage()
    assert img.pixelColor(1, 1).alpha() == 0                 # corner: nothing painted
    assert img.pixelColor(100, 60).alpha() == 255            # middle: the panel
    d.close()
    _done(w, app)


@pytest.fixture
def clip(server, tmp_path):
    """The server's test clip as a file on this computer, with a space in its name."""
    import urllib.request
    path = tmp_path / "my clip.mp4"
    with urllib.request.urlopen(server) as r:
        path.write_bytes(r.read())
    return str(path)


def test_kit_converts_a_file(clip, tmp_path):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.format_combo.setCurrentText("MP3 (audio)")
    w.quality_combo.setCurrentText("320 kbps")
    out = tmp_path / "out"
    out.mkdir()
    w.out_edit.setText(str(out))
    w.url_edit.setText(clip)
    assert w.download_btn.text() == "CONVERT" and w.url_prefix.text() == "FILE"
    assert w.format_combo.findText("MKV (video)") >= 0
    w.format_combo.setCurrentText("MKV (video)")
    assert w.quality_combo.currentText() == "Original"
    w.download_btn.click()
    assert w.converting and w.url_edit.text() == ""                # still on its tab, ready for another file
    w.download_tab.click()
    assert w.download_btn.text() == "DOWNLOAD" and w.url_prefix.text() == "LINK"
    assert (w.format_combo.currentText(), w.quality_combo.currentText()) == ("MP3 (audio)", "320 kbps")
    assert w.format_combo.findText("MKV (video)") < 0
    _wait(app, lambda: not w.busy)
    assert w.name_label.text() == "COMPLETED !", w.name_label.text()
    assert os.listdir(out) == ["my clip.mkv"]
    assert int(w.settings.value("stats/count", 0)) == 0            # not a download
    w.url_edit.setText(clip)
    assert w.format_combo.currentText() == "MKV (video)"           # the converter's own choice is kept
    _done(w, app)


def test_kit_files_from_picker_and_drop(clip, tmp_path, monkeypatch):
    from PySide6.QtCore import QMimeData, QPointF, QUrl
    from PySide6.QtGui import QDropEvent
    from media_downloader import gui
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    monkeypatch.setattr(gui.QFileDialog, "getOpenFileNames", lambda *a: ([clip, clip], ""))
    w.convert_tab.click()
    w.download_btn.click()                                         # an error on screen...
    assert w.name_label.text() == "Choose a file first" and not w.queue
    w.paste_btn.click()
    assert w.converting and w.url_edit.text().count('"') == 4
    assert not w.url_edit.property("error")                        # ...goes once files are picked
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(clip)])
    w.download_tab.click()
    assert not w.converting
    w.dropEvent(QDropEvent(QPointF(300, 260), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    assert w.converting and os.path.samefile(w.url_edit.text(), clip)
    os.rename(clip, clip + ".moved")                                # gone before the click
    w.download_btn.click()
    assert w.converting and not w.queue and not w.busy
    assert w.name_label.property("state") == "error"
    mime = QMimeData()
    mime.setText(" https://youtu.be/x ")
    w._take(mime)
    assert not w.converting and w.url_edit.text() == "https://youtu.be/x"
    _done(w, app)


def test_hundreds_of_files_fit_the_link_field(tmp_path):
    app = QApplication.instance() or QApplication([])
    from media_downloader.converter import files_text, local_files
    w = _kit(app)
    paths = [str(tmp_path / f"{'long name ' * 8}{i}.mp4") for i in range(400)]
    for p in paths:
        open(p, "w").close()
    w.url_edit.setText(files_text(paths))
    assert len(w.url_edit.text()) > 40000 and local_files(w.url_edit.text()) == paths and w.converting
    _done(w, app)


def test_closing_with_a_file_keeps_the_download_choices(clip):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    w.format_combo.setCurrentText("MP3 (audio)")
    w.quality_combo.setCurrentText("320 kbps")
    w.url_edit.setText(clip)
    w.format_combo.setCurrentText("MKV (video)")
    w._save_settings()
    assert (w.settings.value("format"), w.settings.value("quality")) == ("MP3 (audio)", "320 kbps")
    _done(w, app)


def test_kit_tabs_keep_their_own_text(clip):
    app = QApplication.instance() or QApplication([])
    w = _kit(app)
    assert w.download_tab.isChecked() and not w.convert_tab.isChecked()
    w.url_edit.setText("https://youtu.be/x")
    w.convert_tab.click()
    assert w.convert_tab.isChecked() and not w.download_tab.isChecked()
    assert w.url_edit.text() == "" and w.paste_btn.text() == "FILES"
    w.convert_tab.click()                                          # the open tab stays open
    assert w.convert_tab.isChecked() and w.converting
    w.url_edit.setText(clip)
    w.download_tab.click()
    assert w.url_edit.text() == "https://youtu.be/x" and w.paste_btn.text() == "PASTE"
    w.convert_tab.click()
    assert w.url_edit.text() == clip
    w.url_edit.setText("https://youtu.be/new")                     # a dropped link, then a dropped file
    w.url_edit.setText(clip)
    w.download_tab.click()
    assert w.url_edit.text() == ""                                 # the old link doesn't come back
    _done(w, app)


def test_kit_controls_fit_the_display():
    app = QApplication.instance() or QApplication([])
    from media_downloader import kit_theme
    w = _kit(app)
    rows = [[w.download_tab, w.convert_tab], [w.url_edit, w.paste_btn], [w.format_combo, w.quality_combo],
            [w.out_edit, w.browse_btn], [w.download_btn], [w.bar], [w.cancel_btn, w.open_btn],
            [w.update_btn, w.uninstall_btn]]
    for above, below in zip(rows, rows[1:]):
        assert max(c.geometry().bottom() for c in above) < min(c.geometry().top() for c in below)
    for row in rows:
        for a, b in zip(row, row[1:]):
            assert a.geometry().right() < b.geometry().left()
        for c in row:
            r = c.geometry()
            assert all(kit_theme.SCREEN.contains(p.toPointF()) for p in (r.bottomLeft(), r.bottomRight()))
    for tab in (w.download_tab, w.convert_tab):
        tab.click()
        for b in (w.download_tab, w.convert_tab, w.paste_btn, w.cancel_btn, w.open_btn):
            assert b.fontMetrics().horizontalAdvance(b.text()) < b.width() - 8
    _done(w, app)


def test_classic_window_converts_a_file(clip, tmp_path):
    from media_downloader.gui import MainWindow
    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    _reset(w.settings)
    w.show()
    w.out_edit.setText(str(tmp_path / "out"))
    w.url_edit.setText(clip)
    w.format_combo.setCurrentText("GIF (animated)")
    w.gif_dur.setValue(1)
    w.download_btn.click()
    _wait(app, lambda: not w.busy)
    assert w.table.item(0, 2).text() == "✔ Saved: my clip.gif"
    w.close()
    _reset(w.settings)
