"""Still preview of a link: its thumbnail (or, if it has none, one frame of the video),
for the GUI to show behind the controls while it downloads. No Qt here; the image goes
out through a callback.
"""
from __future__ import annotations

import os
import subprocess
import threading
from typing import Callable, Optional

from . import x_posts
from .core import _no_window_kwargs, find_ffmpeg, js_runtime_opts

PREVIEW_FORMAT = "bv*[height<=480]/b[height<=480]/wv*/w/b"


def resolve(url: str) -> dict:
    """Stream URL, headers and thumbnail for the first video at `url` (no download)."""
    if os.path.isabs(url):              # a file being converted: ffmpeg reads it directly
        return {"url": "file:" + url, "headers": {}, "thumbnail": None, "title": ""}
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True,
            "format": PREVIEW_FORMAT, "playlist_items": "1"}
    opts.update(js_runtime_opts())
    import yt_dlp
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = x_posts.extract_info(ydl, url)
        if info.get("_type") == "playlist":
            entries = [e for e in (info.get("entries") or []) if e]
            if not entries:
                raise RuntimeError("nothing to preview")
            info = entries[0]
        fmt = info
        if not info.get("url") and info.get("requested_formats"):
            fmt = info["requested_formats"][0]
        thumb = None
        if info.get("thumbnail"):
            try:
                thumb = ydl.urlopen(info["thumbnail"]).read()
            except Exception:  # noqa: BLE001  a thumbnail is a nice-to-have
                thumb = None
    return {"url": fmt.get("url"), "headers": fmt.get("http_headers") or info.get("http_headers") or {},
            "thumbnail": thumb, "title": info.get("title") or ""}


class Previewer:
    """One preview at a time. start(url) replaces the previous one; stop() ends it."""

    def __init__(self, width: int, height: int,
                 on_frame: Callable[[int, int, bytes], None],
                 on_thumb: Callable[[bytes], None] = lambda b: None):
        self.w, self.h = width - width % 2, height - height % 2
        self.on_frame = on_frame
        self.on_thumb = on_thumb
        self._gen = 0
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

    # -- public --------------------------------------------------------------
    def start(self, url: str):
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._kill()
        threading.Thread(target=self._run, args=(url, gen), daemon=True).start()

    def stop(self):
        with self._lock:
            self._gen += 1
            self._kill()

    # -- internals -----------------------------------------------------------
    def _alive(self, gen: int) -> bool:
        return gen == self._gen

    def _kill(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.kill()
            except OSError:
                pass
        self._proc = None

    def _run(self, url: str, gen: int):
        """Show one still: the link's thumbnail, or else a single frame grabbed from the video."""
        try:
            src = resolve(url)
            if not self._alive(gen):
                return
            if src["thumbnail"]:
                with self._lock:
                    if self._alive(gen):
                        self.on_thumb(src["thumbnail"])
                return
            ffmpeg = find_ffmpeg()
            if not ffmpeg or not src["url"]:
                return
            vf = f"scale={self.w}:{self.h}:force_original_aspect_ratio=increase,crop={self.w}:{self.h}"
            hdrs = "".join(f"{k}: {v}\r\n" for k, v in src["headers"].items())
            cmd = ([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin"]
                   + (["-headers", hdrs] if hdrs else [])
                   + ["-ss", "1", "-i", src["url"], "-frames:v", "1", "-an", "-vf", vf,
                      "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
            self._pump(cmd, gen)
        except Exception:  # noqa: BLE001  previews fail quietly; downloads still work
            return

    def _pump(self, cmd: list[str], gen: int):
        """Run ffmpeg and forward its frames until it ends or this preview is replaced."""
        with self._lock:
            if not self._alive(gen):
                return
            self._proc = proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                 **_no_window_kwargs())
        size = self.w * self.h * 3
        try:
            while self._alive(gen):
                buf = proc.stdout.read(size)
                if len(buf) < size:
                    break
                with self._lock:
                    if not self._alive(gen):
                        break
                    self.on_frame(self.w, self.h, buf)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
