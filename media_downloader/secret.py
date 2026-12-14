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


class MoviePlayer:
    def __init__(self, path: str, on_frame, on_end, max_w: int = 720):
        self.path, self.on_frame, self.on_end, self.max_w = path, on_frame, on_end, max_w
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._wav: str | None = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self._stop.set()
        sound.stop()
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
            subprocess.run([ff, "-v", "error", "-y", "-i", self.path, "-vn", "-ac", "2", "-ar", "44100",
                            self._wav], stdin=subprocess.DEVNULL, **_no_window())
            if self._stop.is_set():
                return
            self._proc = subprocess.Popen(
                [ff, "-v", "error", "-i", self.path, "-an", "-vf", f"scale={w}:{h}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                bufsize=w * h * 3 * 4, **_no_window())
            size = w * h * 3
            sound.play_file(self._wav)
            t0 = time.monotonic()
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
            threading.Thread(target=self._cleanup, daemon=True).start()

    def _cleanup(self):
        time.sleep(1.0)                              # Windows may still hold the file a moment
        if self._wav:
            try:
                os.remove(self._wav)
            except OSError:
                pass
