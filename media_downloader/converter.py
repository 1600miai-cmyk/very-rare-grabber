"""Converts files already on this computer from one format to another (no GUI code here).

Uses the same ffmpeg as the downloads. Streams the new format can hold as they are get copied
(fast, no quality lost); the others are encoded again.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional

from .core import (AUDIO_QUALITIES, VIDEO_QUALITIES, _leading_int, _no_window_kwargs,
                   default_download_dir, find_ffmpeg, qualities_for, unique_path)

# --------------------------------------------------------------------------- #
# Output choices shown in the UI
# --------------------------------------------------------------------------- #

CONVERT_FORMATS = {
    "MP4 (video)": "mp4",
    "WebM (video)": "webm",
    "MOV (video)": "mov",
    "MKV (video)": "mkv",
    "MP3 (audio)": "mp3",
    "M4A (audio)": "m4a",
    "WAV (audio)": "wav",
    "FLAC (audio)": "flac",
    "OGG (audio)": "ogg",
    "GIF (animated)": "gif",
}

ORIGINAL = "Original"           # keep the picture size of the file

INPUT_EXTS = ("mp4", "m4v", "mov", "mkv", "webm", "avi", "wmv", "flv", "mpg", "mpeg", "ts", "mts", "m2ts",
              "3gp", "ogv", "gif", "mp3", "m4a", "aac", "wav", "flac", "ogg", "opus", "wma", "aif", "aiff")


@dataclass(frozen=True)
class VideoTarget:
    """How a video format is written, and which codecs it takes without encoding them again."""
    encode_video: tuple[str, ...]
    encode_audio: tuple[str, ...]
    copy_video: frozenset[str]
    copy_audio: frozenset[str]
    extra: tuple[str, ...] = ()


# H.264 + AAC plays everywhere (same choice as the downloads)
_H264 = ("-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p")
_AAC = ("-c:a", "aac", "-b:a", "192k")
_FASTSTART = ("-movflags", "+faststart")

VIDEO_TARGETS = {
    "mp4": VideoTarget(_H264, _AAC, frozenset({"h264"}), frozenset({"aac", "mp3"}), _FASTSTART),
    "mov": VideoTarget(_H264, _AAC, frozenset({"h264"}), frozenset({"aac", "mp3"}), _FASTSTART),
    "mkv": VideoTarget(_H264, _AAC,
                       frozenset({"h264", "h264-other", "hevc", "av1", "vp8", "vp9", "mpeg4", "mpeg2video"}),
                       frozenset({"aac", "mp3", "opus", "vorbis", "flac", "ac3", "eac3", "dts"})),
    "webm": VideoTarget(("-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-deadline", "good",
                         "-cpu-used", "4", "-row-mt", "1", "-pix_fmt", "yuv420p"),
                        ("-c:a", "libopus", "-b:a", "160k", "-ac", "2"),
                        frozenset({"vp8", "vp9", "av1"}), frozenset({"opus", "vorbis"})),
}

# -ac 2: Opus refuses some surround layouts, and high bitrates on a mono file
AUDIO_TARGETS = {
    "mp3": ("-c:a", "libmp3lame"),
    "m4a": ("-c:a", "aac", *_FASTSTART),
    "ogg": ("-c:a", "libopus", "-ac", "2"),
    "wav": ("-c:a", "pcm_s16le"),
    "flac": ("-c:a", "flac"),
}
LOSSLESS = {"wav", "flac"}


def convert_qualities(ext: str) -> list[str]:
    if ext in VIDEO_TARGETS:
        return [ORIGINAL, *VIDEO_QUALITIES]
    if ext == "ogg":
        return AUDIO_QUALITIES
    if ext == "flac":
        return ["Lossless"]
    return qualities_for(ext)


# --------------------------------------------------------------------------- #
# Files in the link field: a path, or several paths in double quotes
# --------------------------------------------------------------------------- #

def _is_file(path: str) -> bool:
    return os.path.isabs(path) and os.path.isfile(path)


def local_files(text: str) -> list[str]:
    """The files named in the link field, or [] when it holds anything else."""
    text = text.strip()
    if _is_file(text.strip('"')):
        return [text.strip('"')]
    parts = [quoted or bare for quoted, bare in re.findall(r'"([^"]+)"|(\S+)', text)]
    return parts if parts and all(_is_file(p) for p in parts) else []


def files_text(paths: list[str]) -> str:
    """What the link field shows for these files (local_files reads it back)."""
    paths = [os.path.normpath(p) for p in paths]
    return paths[0] if len(paths) == 1 else " ".join(f'"{p}"' for p in paths)


# --------------------------------------------------------------------------- #
# What is in the file
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class MediaInfo:
    duration: float = 0.0               # seconds, 0 = unknown
    video: Optional[str] = None         # codec; "h264-other" = H.264 many players can't show
    audio: Optional[str] = None
    short_side: int = 0                 # the 1080 of 1920x1080 and of 1080x1920


_STREAM = re.compile(r"^\s*Stream #0:\d+(?:\[\w+\])?(?:\([^)]*\))?: (Video|Audio): (\w+)(.*)$", re.M)
_DURATION = re.compile(r"^\s*Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", re.M)
_INPUT = re.compile(r"^Input #0, (\S+), from ", re.M)
# text files that name other files: converting one someone sent would copy those into the result
PLAYLISTS = {"hls", "concat", "dash", "imf"}


def parse_info(text: str) -> MediaInfo:
    """Read ffmpeg's description of a file (the app ships no ffprobe)."""
    video = audio = None
    short_side = 0
    for kind, codec, rest in _STREAM.findall(text):
        if kind == "Audio":
            audio = audio or codec
        elif video is None and "(attached pic)" not in rest:      # a cover is not a video
            video = codec
            if codec == "h264" and not re.search(r", yuvj?420p\b", rest):
                video = "h264-other"
            size = re.search(r", (\d+)x(\d+)", rest)
            short_side = min(int(size[1]), int(size[2])) if size else 0
    source = _INPUT.search(text)
    if source and re.match(r"image2|\w+_pipe\b", source[1]):
        video = None                    # a still picture
    if source and source[1] in PLAYLISTS:
        video = audio = None
    d = _DURATION.search(text)
    duration = int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]) if d else 0.0
    return MediaInfo(duration, video, audio, short_side)


def _input(path: str) -> list[str]:
    return ["-i", "file:" + path]       # file: = never read a name like "a:b.mp4" as a protocol


# --------------------------------------------------------------------------- #
# ffmpeg commands
# --------------------------------------------------------------------------- #

@dataclass
class ConvertJob:
    path: str
    ext: str                            # a value of CONVERT_FORMATS
    quality: str = ORIGINAL             # entry from convert_qualities(ext)
    out_dir: str = field(default_factory=default_download_dir)
    gif_fps: int = 15
    gif_start: float = 0.0              # seconds
    gif_duration: float = 0.0           # seconds, 0 = whole clip

    @property
    def source(self) -> str:
        return self.path


def _video_args(job: ConvertJob, info: MediaInfo, copy: bool) -> list[str]:
    target = VIDEO_TARGETS[job.ext]
    limit = _leading_int(job.quality)                # None for ORIGINAL
    smaller = bool(limit) and info.short_side > limit
    args = ["-map", "0:V:0", "-map", "0:a:0?"]
    if copy and not smaller and info.video in target.copy_video:
        args += ["-c:v", "copy"]
    else:                                            # encoders want even sizes
        side = f"trunc(min({limit}\\,{{0}})/2)*2" if smaller else "trunc({0}/2)*2"
        w, h = side.format("iw"), side.format("ih")
        if smaller:                                  # the short side shrinks, the other follows
            w, h = f"if(gt(iw\\,ih)\\,-2\\,{w})", f"if(gt(iw\\,ih)\\,{h}\\,-2)"
        args += ["-vf", f"scale={w}:{h}", *target.encode_video]
    if copy and info.audio in target.copy_audio:
        args += ["-c:a", "copy"]
    else:
        args += target.encode_audio
    return [*args, *target.extra]


def _audio_args(job: ConvertJob) -> list[str]:
    args = ["-map", "0:a:0", *AUDIO_TARGETS[job.ext]]
    kbps = _leading_int(job.quality)
    return args if job.ext in LOSSLESS or not kbps else [*args, "-b:a", f"{kbps}k"]


def _gif_cmds(head: list[str], job: ConvertJob, dst: str, workdir: str) -> list[list[str]]:
    """Palette first, then the GIF: two passes, so a long clip never has to fit in memory."""
    cut = []
    if job.gif_start > 0:
        cut += ["-ss", f"{job.gif_start:.3f}"]
    if job.gif_duration > 0:
        cut += ["-t", f"{job.gif_duration:.3f}"]
    src = [*cut, *_input(job.path)]
    palette = os.path.join(workdir, "palette.png")
    look = f"fps={job.gif_fps},scale=min({_leading_int(job.quality) or 480}\\,iw):-2:flags=lanczos"
    return [
        [*head, *src, "-map", "0:V:0", "-vf", f"{look},palettegen=stats_mode=diff", "-update", "1", palette],
        [*head, *src, *_input(palette), "-filter_complex",
         f"[0:V:0]{look}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
         "-loop", "0", dst],
    ]


def convert_cmds(ffmpeg: str, job: ConvertJob, info: MediaInfo, dst: str, workdir: str,
                 copy: bool = True) -> list[list[str]]:
    """The ffmpeg calls that write `dst`. copy=False encodes everything again."""
    head = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-nostats", "-progress", "pipe:1"]
    if job.ext == "gif":
        return _gif_cmds(head, job, dst, workdir)
    args = _video_args(job, info, copy) if job.ext in VIDEO_TARGETS else _audio_args(job)
    return [[*head, *_input(job.path), *args, dst]]


# --------------------------------------------------------------------------- #
# The runner (same shape as core.Downloader)
# --------------------------------------------------------------------------- #

class Converter:
    """Run one ConvertJob. Callbacks are invoked from the calling (worker) thread."""

    def __init__(self, job: ConvertJob,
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

    def run(self) -> str:
        """Returns the path of the new file. Raises on failure / cancel."""
        job = self.job
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("ffmpeg not found. Install it, or `pip install imageio-ffmpeg`.")
        if not os.path.isfile(job.path):
            raise RuntimeError("That file is gone.")
        self.on_title(os.path.basename(job.path))
        self.on_progress(-1, "Reading the file…")
        os.makedirs(job.out_dir, exist_ok=True)
        workdir = tempfile.mkdtemp(prefix="mdl_")
        try:
            info = self._probe(ffmpeg, workdir)
            name = os.path.splitext(os.path.basename(job.path))[0] + "." + job.ext
            made = os.path.join(workdir, name)
            error = self._attempt(convert_cmds(ffmpeg, job, info, made, workdir), info, made, workdir)
            if error and job.ext in VIDEO_TARGETS:
                # some streams can't move to another container as they are: encode them
                self.on_log("Copying failed, encoding instead…")
                error = self._attempt(convert_cmds(ffmpeg, job, info, made, workdir, copy=False),
                                      info, made, workdir)
            if error:
                raise RuntimeError(f"Conversion failed: {error}")
            final = unique_path(os.path.join(job.out_dir, name))
            shutil.move(made, final)
            self.on_progress(100, "Done")
            return final
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _probe(self, ffmpeg: str, workdir: str) -> MediaInfo:
        """What the file holds; raises when it can't become the wanted format."""
        _code, text = self._ffmpeg([ffmpeg, "-hide_banner", "-nostdin", *_input(self.job.path)], workdir)
        info = parse_info(text)
        if not info.video and not info.audio:
            raise RuntimeError("Not a video or audio file.")
        if self.job.ext in AUDIO_TARGETS:
            if not info.audio:
                raise RuntimeError("This file has no sound, so there is no audio to save.")
        elif not info.video:
            raise RuntimeError("This file is only sound: pick an audio format.")
        return info

    def _attempt(self, cmds: list[list[str]], info: MediaInfo, made: str, workdir: str) -> str:
        """Run the commands in order. Returns "" when `made` was written, else what went wrong."""
        for i, cmd in enumerate(cmds):
            self.on_log(" ".join(cmd))
            self.on_progress(-1, "Converting…")
            code, text = self._ffmpeg(cmd, workdir, lambda s, i=i: self._report(s, i, len(cmds), info))
            if text.strip():
                self.on_log(text.strip()[-2000:])
            if code != 0:
                return (text.strip().splitlines() or [f"ffmpeg stopped ({code})"])[-1]
        return "" if os.path.isfile(made) and os.path.getsize(made) else "ffmpeg wrote nothing"

    def _report(self, seconds: float, step: int, steps: int, info: MediaInfo):
        total = info.duration
        if self.job.ext == "gif":
            total -= self.job.gif_start
            if self.job.gif_duration > 0:
                total = min(total, self.job.gif_duration)
        if total > 0:
            done = max(0.0, min(1.0, seconds / total))
            self.on_progress((step + done) / steps * 100, "Converting…")

    def _ffmpeg(self, cmd: list[str], workdir: str,
                on_time: Callable[[float], None] = lambda s: None) -> tuple[int, str]:
        """Run ffmpeg until it ends or Cancel. Returns (exit code, what it said)."""
        # messages go to a file: a full pipe nobody reads would block ffmpeg
        with open(os.path.join(workdir, "ffmpeg.log"), "w+b") as said:
            self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=said,
                                          text=True, encoding="utf-8", errors="replace", **_no_window_kwargs())
            if self.cancel_event.is_set():           # Cancel came before there was a process to stop
                self._proc.kill()
            with self._proc.stdout as out:
                for line in out:
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.lstrip("-").isdigit():
                        on_time(int(value) / 1e6)
            code = self._proc.wait()
            if self.cancel_event.is_set():
                raise RuntimeError("Cancelled")
            said.seek(0)
            return code, said.read().decode("utf-8", "replace")
