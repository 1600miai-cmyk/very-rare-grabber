"""Download + conversion engine (no GUI code here).

Wraps yt-dlp for fetching and ffmpeg for merging / converting.
"""
from __future__ import annotations

import contextlib
import functools
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import x_posts

# yt-dlp is heavy to import (~0.5 s, more on a cold disk): it is loaded on first use, or ahead
# of time by preload() while the start-up screen shows.


def preload():
    """Warm everything slow (start-up screen runs this on a background thread)."""
    import yt_dlp  # noqa: F401
    import yt_dlp.extractor  # noqa: F401  the extractor registry is the bulk of it
    find_ffmpeg()
    find_js_runtime()


def _cancelled() -> Exception:
    """yt-dlp's own 'stop now' exception, so it unwinds a download cleanly."""
    from yt_dlp.utils import DownloadCancelled
    return DownloadCancelled("Cancelled by user")

# --------------------------------------------------------------------------- #
# Output choices shown in the UI
# --------------------------------------------------------------------------- #

FORMATS = {
    "MP4 (video)": "mp4",
    "WebM (video)": "webm",
    "MP3 (audio)": "mp3",
    "M4A (audio)": "m4a",
    "WAV (audio)": "wav",
    "GIF (animated)": "gif",
}

VIDEO_QUALITIES = ["2160p (4K)", "1440p", "1080p", "720p", "480p", "360p"]
AUDIO_QUALITIES = ["320 kbps", "256 kbps", "192 kbps", "128 kbps"]
GIF_WIDTHS = ["320 px", "480 px", "640 px", "800 px"]
GIF_FPS = ["10 fps", "15 fps", "20 fps", "25 fps"]
BROWSERS = ["None", "chrome", "firefox", "edge", "safari", "brave", "opera", "chromium", "vivaldi"]

VIDEO_EXTS = {"mp4", "webm"}
AUDIO_EXTS = {"mp3", "m4a", "wav"}


def qualities_for(ext: str) -> list[str]:
    if ext in VIDEO_EXTS:
        return VIDEO_QUALITIES
    if ext == "mp3" or ext == "m4a":
        return AUDIO_QUALITIES
    if ext == "wav":
        return ["Lossless (16-bit PCM)"]
    if ext == "gif":
        return GIF_WIDTHS
    return ["Best"]


def _leading_int(text: str) -> Optional[int]:
    digits = ""
    for ch in text:
        if ch.isdigit():
            digits += ch
        elif digits:
            break
    return int(digits) if digits else None


@dataclass
class Job:
    url: str
    ext: str                      # mp4 / webm / mp3 / m4a / wav / gif
    quality: str = "1080p"        # entry from qualities_for(ext)
    out_dir: str = field(default_factory=lambda: default_download_dir())
    gif_fps: int = 15
    gif_start: float = 0.0        # seconds
    gif_duration: float = 10.0    # seconds, 0 = whole clip
    cookies_browser: str = "None"
    embed_metadata: bool = True

    @property
    def source(self) -> str:
        return self.url


# --------------------------------------------------------------------------- #
# Tool discovery (ffmpeg + JS runtime). Works from source and from a PyInstaller build.
# --------------------------------------------------------------------------- #

def _bundle_dir() -> Optional[str]:
    return getattr(sys, "_MEIPASS", None)


@functools.lru_cache(maxsize=None)
def find_ffmpeg() -> Optional[str]:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    b = _bundle_dir()
    if b and os.path.isfile(os.path.join(b, "bin", exe)):
        return os.path.join(b, "bin", exe)
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff  # system ffmpeg usually ships ffprobe too, which is nicer
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


QJS = "qjs.exe" if os.name == "nt" else "qjs"


@functools.lru_cache(maxsize=None)
def find_js_runtime() -> Optional[tuple[str, str]]:
    """yt-dlp needs a JavaScript runtime for full YouTube support. The app ships
    QuickJS-ng (2 MB); a source checkout can also use tools/get_qjs.py or Deno.
    Returns (yt-dlp runtime name, path) or None."""
    places = [os.path.join(b, "bin") for b in (_bundle_dir(),) if b]
    places.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin"))
    for d in places:
        if os.path.isfile(os.path.join(d, QJS)):
            return "quickjs", os.path.join(d, QJS)
    for name, exe in (("quickjs", "qjs"), ("deno", "deno")):
        p = shutil.which(exe)
        if p:
            return name, p
    return None


def js_runtime_opts() -> dict:
    rt = find_js_runtime()
    return {"js_runtimes": {rt[0]: {"path": rt[1]}}} if rt else {}


def default_download_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), "Downloads")
    return d if os.path.isdir(d) else os.path.expanduser("~")


def _no_window_kwargs() -> dict:
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


# --------------------------------------------------------------------------- #
# yt-dlp option building
# --------------------------------------------------------------------------- #

def build_ydl_opts(job: Job, workdir: str, ffmpeg: Optional[str]) -> dict:
    opts: dict = {
        "outtmpl": os.path.join(workdir, "%(title).120B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "windowsfilenames": True,
        "quiet": True,
        "no_warnings": False,
        "noprogress": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
        "postprocessors": [],
    }
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    opts.update(js_runtime_opts())
    if job.cookies_browser and job.cookies_browser != "None":
        opts["cookiesfrombrowser"] = (job.cookies_browser,)

    ext = job.ext
    if ext in VIDEO_EXTS:
        height = _leading_int(job.quality) if job.quality != "Best" else None
        sort = []
        if height:
            sort.append(f"res:{height}")
        if ext == "mp4":
            # H.264 + AAC so the file plays everywhere (Windows Films & TV / Media Player,
            # QuickTime, phones, editors). "Best" therefore means the best H.264, which is
            # 1080p on YouTube; AV1/VP9 in an .mp4 often won't open on a stock Windows PC.
            # Only an explicit 1440p/4K pick (no H.264 exists there) falls back to AV1/VP9.
            if height and height > 1080:
                sort += ["ext:mp4:m4a", "acodec:aac"]
            else:
                sort += ["vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
        else:
            sort += ["ext:webm:webm"]
        opts["format"] = "bv*+ba/b"
        opts["format_sort"] = sort
        opts["merge_output_format"] = ext
        if ext == "mp4":
            # Single-file sources (e.g. some X posts) may not be mp4: remux without re-encoding
            opts["postprocessors"].append({"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"})
        else:
            # WebM only holds VP8/VP9/AV1, so non-webm sources (X is H.264-only) get re-encoded
            opts["postprocessors"].append({"key": "FFmpegVideoConvertor", "preferedformat": "webm"})
        if job.embed_metadata:
            opts["postprocessors"].append({"key": "FFmpegMetadata", "add_metadata": True})

    elif ext in AUDIO_EXTS:
        opts["format"] = "bestaudio/best"
        pp = {"key": "FFmpegExtractAudio", "preferredcodec": ext}
        kbps = _leading_int(job.quality)
        if ext in ("mp3", "m4a") and kbps:
            pp["preferredquality"] = str(kbps)
        opts["postprocessors"].append(pp)
        if job.embed_metadata and ext != "wav":
            opts["postprocessors"].append({"key": "FFmpegMetadata", "add_metadata": True})

    elif ext == "gif":
        width = _leading_int(job.quality) or 480
        # No audio needed; grab a modest-resolution stream to keep it fast
        opts["format"] = "bv*/b"
        opts["format_sort"] = [f"res:{max(360, min(1080, width * 2))}", "ext:mp4"]
    else:
        raise ValueError(f"Unsupported format: {ext}")
    return opts


def gif_ffmpeg_cmd(ffmpeg: str, src: str, dst: str, width: int, fps: int,
                   start: float = 0.0, duration: float = 0.0) -> list[str]:
    """Two-stage palette GIF encode in a single ffmpeg call (good quality, sane size)."""
    vf = (f"fps={fps},scale={width}:-2:flags=lanczos,split[a][b];"
          f"[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    if start and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration and duration > 0:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", src, "-filter_complex", vf, "-loop", "0", dst]
    return cmd


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{root} ({i}){ext}"):
        i += 1
    return f"{root} ({i}){ext}"


# --------------------------------------------------------------------------- #
# The runner
# --------------------------------------------------------------------------- #

COOKIE_BROWSERS = ("firefox", "edge", "chrome", "brave", "opera", "safari")
_INSTAGRAM = re.compile(r"^(https?://)?([a-z0-9-]+\.)*(instagram\.com|instagr\.am)(/|$)", re.I)


def is_instagram(url: str) -> bool:
    return bool(_INSTAGRAM.match(url.strip()))


def _wants_login(err: Exception) -> bool:
    m = str(err).lower()
    return any(k in m for k in ("login", "log in", "cookies", "rate-limit", "rate limit",
                                "not available", "private", "unable to extract"))


class _Logger:
    def __init__(self, cb: Callable[[str], None]):
        self.cb = cb

    def debug(self, msg):
        if not msg.startswith("[debug]"):
            self.cb(msg)

    def info(self, msg):
        self.cb(msg)

    def warning(self, msg):
        self.cb(f"Warning: {msg}")

    def error(self, msg):
        self.cb(msg)


class Downloader:
    """Run one Job. Callbacks are invoked from the calling (worker) thread."""

    def __init__(self, job: Job,
                 on_progress: Callable[[float, str], None] = lambda p, s: None,
                 on_log: Callable[[str], None] = lambda m: None,
                 on_title: Callable[[str], None] = lambda t: None):
        self.job = job
        self.on_progress = on_progress   # percent (0-100, or -1 = busy), status text
        self.on_log = on_log
        self.on_title = on_title
        self.cancel_event = threading.Event()
        self._proc: Optional[subprocess.Popen] = None

    def cancel(self):
        self.cancel_event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def _hook(self, d: dict):
        if self.cancel_event.is_set():
            raise _cancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            pct = (done / total * 100.0) if total else -1
            speed = d.get("speed")
            eta = d.get("eta")
            parts = ["Downloading"]
            if total:
                parts.append(f"{done / 1e6:.1f} / {total / 1e6:.1f} MB")
            if speed:
                parts.append(f"{speed / 1e6:.1f} MB/s")
            if eta is not None:
                parts.append(f"ETA {int(eta)}s")
            self.on_progress(pct, " · ".join(parts))
        elif d.get("status") == "finished":
            self.on_progress(-1, "Processing…")

    def _pp_hook(self, d: dict):
        if self.cancel_event.is_set():
            raise _cancelled()
        if d.get("status") == "started":
            self.on_progress(-1, f"Converting ({d.get('postprocessor', '')})…")

    def run(self) -> str:
        """Returns the path of the final file. Raises on failure / cancel."""
        try:
            return self._run()
        except Exception as e:
            if "unable to obtain file audio codec" in str(e):
                raise RuntimeError("This video has no sound, so there is no audio to save.") from e
            raise

    def _run(self) -> str:
        job = self.job
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("ffmpeg not found. Install it, or `pip install imageio-ffmpeg`.")
        os.makedirs(job.out_dir, exist_ok=True)
        workdir = tempfile.mkdtemp(prefix="mdl_")
        try:
            opts = build_ydl_opts(job, workdir, ffmpeg)
            opts["progress_hooks"] = [self._hook]
            opts["postprocessor_hooks"] = [self._pp_hook]
            opts["logger"] = _Logger(self.on_log)

            self.on_progress(-1, "Fetching info…")
            import yt_dlp
            with self._open_ydl(yt_dlp, opts) as (ydl, info):
                if info.get("_type") == "playlist":
                    entries = [e for e in (info.get("entries") or []) if e]
                    if not entries:
                        raise RuntimeError("No downloadable media found at that link.")
                    info = entries[0]
                    if len(entries) > 1:
                        self.on_log(f"Link has {len(entries)} items, downloading the first one.")
                title = info.get("title") or info.get("id") or job.url
                self.on_title(title)
                if self.cancel_event.is_set():
                    raise _cancelled()
                info = ydl.process_ie_result(info, download=True)

            produced = self._find_output(info, workdir)

            if job.ext == "gif":
                self.on_progress(-1, "Making GIF…")
                width = _leading_int(job.quality) or 480
                gif_path = os.path.splitext(produced)[0] + ".gif"
                if os.path.normcase(gif_path) == os.path.normcase(produced):
                    # already a GIF: ffmpeg can't read and write the same file
                    produced = os.path.splitext(produced)[0] + ".source.gif"
                    os.replace(gif_path, produced)
                cmd = gif_ffmpeg_cmd(ffmpeg, produced, gif_path, width, job.gif_fps,
                                     job.gif_start, job.gif_duration)
                self.on_log(" ".join(cmd))
                self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE, text=True,
                                              **_no_window_kwargs())
                _, err = self._proc.communicate()
                if self.cancel_event.is_set():
                    raise _cancelled()
                if self._proc.returncode != 0 or not os.path.isfile(gif_path):
                    raise RuntimeError(f"GIF conversion failed: {err.strip()[-500:]}")
                produced = gif_path

            final = unique_path(os.path.join(job.out_dir, os.path.basename(produced)))
            shutil.move(produced, final)
            self.on_progress(100, "Done")
            return final
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    @contextlib.contextmanager
    def _open_ydl(self, yt_dlp, opts: dict):
        """Yields (YoutubeDL, info) for the job's link. Instagram often hides reels and
        videos behind a login: if it asks for one, try again with the login of a browser on
        this computer (only for that Instagram request) before giving up."""
        tries = [None]
        if is_instagram(self.job.url) and "cookiesfrombrowser" not in opts:
            tries += [(b,) for b in COOKIE_BROWSERS]
        first_error = None
        for cookies in tries:
            o = dict(opts)
            if cookies:
                o["cookiesfrombrowser"] = cookies
                self.on_log(f"Instagram asks for a login, trying the {cookies[0]} login…")
            ydl = yt_dlp.YoutubeDL(o)
            try:
                try:
                    info = x_posts.extract_info(ydl, self.job.url, self.on_log)
                except Exception as e:
                    if self.cancel_event.is_set():
                        raise
                    if cookies is None and (len(tries) == 1 or not _wants_login(e)):
                        raise                 # not a login wall: the usual error
                    first_error = first_error or e
                    continue                  # this browser had no usable login: next one
                yield ydl, info
                return
            finally:
                ydl.close()
        raise RuntimeError("Instagram needs a login for this one. Log in to instagram.com "
                           "in Firefox, Edge or Chrome on this computer, then try again.") \
            from first_error

    def _find_output(self, info: dict, workdir: str) -> str:
        for rd in info.get("requested_downloads") or []:
            p = rd.get("filepath")
            if p and os.path.isfile(p):
                return p
        p = info.get("filepath")
        if p and os.path.isfile(p):
            return p
        # Fallback: biggest non-temp file in the work dir
        files = [os.path.join(workdir, f) for f in os.listdir(workdir)
                 if not f.endswith((".part", ".ytdl", ".temp"))]
        files = [f for f in files if os.path.isfile(f)]
        if not files:
            raise RuntimeError("Download finished but no output file was produced.")
        return max(files, key=os.path.getsize)
