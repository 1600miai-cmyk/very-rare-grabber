"""The SATURN easter egg: plays media/saturn.mp4 inside the display, with its sound.

No video library needed: the bundled ffmpeg decodes frames to raw RGB on a pipe and
writes the soundtrack to a temporary WAV, which sound.play_file() plays. Frames are
paced against the wall clock from the moment the sound starts, and late frames are
dropped, so picture and sound stay together.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
import time

from . import sound
from .core import find_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))


def movie_path() -> str:
    return os.path.join(HERE, "media", "saturn.mp4")


def _no_window() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def probe(ff: str, path: str) -> tuple[int, int, float]:
    out = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True,
                         errors="replace", **_no_window()).stderr
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", out)
    fps = re.search(r"([\d.]+) fps", out)
    w, h = (int(m[1]), int(m[2])) if m else (480, 360)
    return w, h, float(fps[1]) if fps else 30.0


MUSIC = 0.4     # the soundtrack plays at 40% (the slider scales that)


class MoviePlayer:
    def __init__(self, path: str, on_frame, on_end, max_w: int = 720, volume: float = 1.0):
        self.path, self.on_frame, self.on_end, self.max_w = path, on_frame, on_end, max_w
        self.volume = volume
        self._t0: float | None = None
        self._ff: str | None = None
        self._vol_timer: threading.Timer | None = None
        self._extra: list[str] = []
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._wav: str | None = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def set_volume(self, v: float):
        """Change the soundtrack volume while it plays (0..1)."""
        self.volume = max(0.0, min(1.0, v))
        if sys.platform == "win32":
            sound.set_win_volume(self.volume * MUSIC)          # live
            return
        # afplay/paplay can't change volume while playing: restart the sound at the same spot
        if self._vol_timer:
            self._vol_timer.cancel()
        self._vol_timer = threading.Timer(0.25, self._restart_audio)
        self._vol_timer.daemon = True
        self._vol_timer.start()

    def _restart_audio(self):
        if self._stop.is_set() or self._t0 is None or not self._wav or not self._ff:
            return
        pos = time.monotonic() - self._t0
        fd, part = tempfile.mkstemp(prefix="vrg_saturn_", suffix=".wav")
        os.close(fd)
        self._extra.append(part)
        subprocess.run([self._ff, "-v", "error", "-y", "-ss", f"{pos + 0.15:.3f}", "-i", self._wav,
                        "-af", f"volume={self.volume * MUSIC:.3f}", part], stdin=subprocess.DEVNULL, **_no_window())
        if not self._stop.is_set():
            sound.stop()
            sound.play_file(part)

    def stop(self):
        self._stop.set()
        if self._vol_timer:
            self._vol_timer.cancel()
        sound.stop()
        sound.set_win_volume(1.0)
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def _run(self):
        ff = find_ffmpeg()
        try:
            if not ff:
                return
            w, h, fps = probe(ff, self.path)
            if w > self.max_w:                       # decode no bigger than the display needs
                w, h = self.max_w, round(h * self.max_w / w / 2) * 2
            fd, self._wav = tempfile.mkstemp(prefix="vrg_saturn_", suffix=".wav")
            os.close(fd)
            self._ff = ff
            subprocess.run([ff, "-v", "error", "-y", "-i", self.path, "-vn", "-ac", "2", "-ar", "44100",
                            self._wav], stdin=subprocess.DEVNULL, **_no_window())
            first = self._wav
            if sys.platform != "win32":
                fd, first = tempfile.mkstemp(prefix="vrg_saturn_", suffix=".wav")
                os.close(fd)
                self._extra.append(first)
                subprocess.run([ff, "-v", "error", "-y", "-i", self._wav, "-af", f"volume={self.volume * MUSIC:.3f}",
                                first], stdin=subprocess.DEVNULL, **_no_window())
            if self._stop.is_set():
                return
            self._proc = subprocess.Popen(
                [ff, "-v", "error", "-i", self.path, "-an", "-vf", f"scale={w}:{h}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                bufsize=w * h * 3 * 4, **_no_window())
            size = w * h * 3
            sound.set_win_volume(self.volume * MUSIC)
            sound.play_file(first)
            t0 = self._t0 = time.monotonic()
            n = 0
            while not self._stop.is_set():
                data = self._proc.stdout.read(size)
                if len(data) < size:
                    break
                due = t0 + n / fps
                n += 1
                now = time.monotonic()
                if now > due + 1.5 / fps:            # behind: drop this frame
                    continue
                if due > now:
                    time.sleep(due - now)
                if not self._stop.is_set():
                    self.on_frame(w, h, data)
        finally:
            if self._proc and self._proc.poll() is None:
                self._proc.kill()
            if not self._stop.is_set():
                time.sleep(0.3)                      # let the last note ring
                self.on_end()
            else:
                sound.stop()
            sound.set_win_volume(1.0)
            threading.Thread(target=self._cleanup, daemon=True).start()

    def _cleanup(self):
        time.sleep(1.0)                              # Windows may still hold the file a moment
        for f in [self._wav, *self._extra]:
            try:
                if f:
                    os.remove(f)
            except OSError:
                pass
