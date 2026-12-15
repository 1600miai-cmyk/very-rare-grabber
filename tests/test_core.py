import sys
"""Offline tests: option building + full download/convert pipeline against a local HTTP server."""
import functools
import http.server
import os
import subprocess
import threading

import pytest

from media_downloader.core import (Downloader, Job, build_ydl_opts, find_ffmpeg,
                                   gif_ffmpeg_cmd, qualities_for, unique_path)

FFMPEG = find_ffmpeg()


def test_qualities():
    assert "1080p" in qualities_for("mp4")
    assert "320 kbps" in qualities_for("mp3")
    assert "480 px" in qualities_for("gif")


def test_mp4_opts_prefer_h264_at_1080():
    o = build_ydl_opts(Job("https://x.com/a/status/1", "mp4", "1080p"), "/tmp", "ffmpeg")
    assert o["format_sort"][0] == "res:1080"
    assert "vcodec:h264" in o["format_sort"]
    assert o["merge_output_format"] == "mp4"


def test_best_mp4_is_playable_h264():
    o = build_ydl_opts(Job("https://youtu.be/x", "mp4", "Best"), "/tmp", "ffmpeg")
    assert not any(s.startswith("res:") for s in o["format_sort"])
    assert o["format_sort"][:2] == ["vcodec:h264", "acodec:aac"]   # plays on any Windows PC


def test_4k_mp4_allows_other_codecs():
    o = build_ydl_opts(Job("https://youtu.be/x", "mp4", "2160p (4K)"), "/tmp", "ffmpeg")
    assert o["format_sort"][0] == "res:2160" and "vcodec:h264" not in o["format_sort"]


def test_mp3_opts():
    o = build_ydl_opts(Job("https://youtu.be/x", "mp3", "320 kbps"), "/tmp", "ffmpeg")
    pp = o["postprocessors"][0]
    assert pp == {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}


def test_gif_cmd():
    cmd = gif_ffmpeg_cmd("ffmpeg", "in.mp4", "out.gif", 480, 15, 2, 5)
    assert cmd[cmd.index("-ss") + 1] == "2.000"
    assert cmd[cmd.index("-t") + 1] == "5.000"
    assert "fps=15,scale=480" in cmd[cmd.index("-filter_complex") + 1]


def test_unique_path(tmp_path):
    p = tmp_path / "a.mp4"
    p.write_text("x")
    assert unique_path(str(p)).endswith("a (1).mp4")


@pytest.mark.parametrize("ext,quality", [
    ("mp4", "720p"), ("webm", "360p"), ("mp3", "192 kbps"), ("m4a", "256 kbps"),
    ("wav", "Lossless"), ("gif", "320 px"),
])
def test_pipeline(server, tmp_path, ext, quality):
    job = Job(server, ext, quality, out_dir=str(tmp_path), gif_duration=2, gif_fps=10)
    events = []
    out = Downloader(job, on_progress=lambda p, s: events.append(s)).run()
    assert out.endswith("." + ext), out
    assert os.path.getsize(out) > 1000
    assert events[-1] == "Done"
    if ext == "gif":
        with open(out, "rb") as f:
            assert f.read(6) in (b"GIF89a", b"GIF87a")


def test_cancel(server, tmp_path):
    dl = Downloader(Job(server, "mp4", "Best", out_dir=str(tmp_path)))
    dl.cancel()
    with pytest.raises(Exception):
        dl.run()
    assert os.listdir(tmp_path) == []


@pytest.mark.skipif(sys.platform == "win32", reason="CI Windows runners run as admin")
def test_not_elevated_off_windows():
    from media_downloader.elevation import drop_admin_or_continue, is_elevated
    assert not is_elevated() and not drop_admin_or_continue()


def test_instagram_links():
    from media_downloader.core import is_instagram
    assert is_instagram("https://www.instagram.com/reel/C1abc/")
    assert is_instagram("https://instagram.com/p/aye83DjauH/")
    assert is_instagram("instagr.am/p/x")
    assert not is_instagram("https://notinstagram.com/reel/x")
    assert not is_instagram("https://x.com/a/status/1")


class _FakeYDL:
    calls = []

    def __init__(self, opts):
        self.cookies = (opts.get("cookiesfrombrowser") or (None,))[0]

    def extract_info(self, url, download=False):
        _FakeYDL.calls.append(self.cookies)
        if self.cookies == "edge":
            return {"id": "ok", "title": "reel"}
        if self.cookies == "firefox":
            raise RuntimeError("could not find firefox cookies database")
        raise RuntimeError("ERROR: [Instagram] x: Requested content is not available, rate-limit reached or login required")

    def close(self):
        pass


class _FakeModule:
    YoutubeDL = _FakeYDL


def test_instagram_login_wall_retries_with_browser_login():
    from media_downloader.core import Downloader, Job
    _FakeYDL.calls = []
    d = Downloader(Job("https://www.instagram.com/reel/abc/", "mp4"))
    with d._open_ydl(_FakeModule, {}) as (ydl, info):
        assert info["title"] == "reel" and ydl.cookies == "edge"
    assert _FakeYDL.calls == [None, "firefox", "edge"]


def test_instagram_login_wall_gives_a_clear_error():
    from media_downloader.core import Downloader, Job, COOKIE_BROWSERS

    class Nobody(_FakeYDL):
        def extract_info(self, url, download=False):
            _FakeYDL.calls.append(self.cookies)
            raise RuntimeError("login required")

    class M:
        YoutubeDL = Nobody
    _FakeYDL.calls = []
    d = Downloader(Job("https://www.instagram.com/reel/abc/", "mp4"))
    with pytest.raises(RuntimeError, match="Instagram needs a login"):
        with d._open_ydl(M, {}):
            pass
    assert _FakeYDL.calls == [None, *COOKIE_BROWSERS]


def test_other_sites_never_use_browser_login():
    from media_downloader.core import Downloader, Job
    _FakeYDL.calls = []
    d = Downloader(Job("https://x.com/a/status/1", "mp4"))
    with pytest.raises(RuntimeError, match="login required"):
        with d._open_ydl(_FakeModule, {}):
            pass
    assert _FakeYDL.calls == [None]
