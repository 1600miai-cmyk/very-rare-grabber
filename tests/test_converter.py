"""Conversions of files on this computer, run for real with the app's ffmpeg."""
import os
import subprocess
import threading
import time

import pytest

from conftest import CLIP_FFMPEG, FFMPEG
from media_downloader.converter import (CONVERT_FORMATS, INPUT_EXTS, ConvertJob, Converter, convert_qualities,
                                        files_text, local_files, parse_info)

PICTURE = ["-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=2"]
TONE = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]


def make(path, *args):
    subprocess.run([CLIP_FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args, str(path)], check=True)
    return str(path)


def info(path):
    said = subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True).stderr
    return parse_info(said.decode("utf-8", "replace"))


def picture_size(path):
    from PySide6.QtGui import QImage
    shot = path + ".png"
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", path, "-frames:v", "1", shot], check=True)
    img = QImage(shot)
    return img.width(), img.height()


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    """One small file of each kind the tests start from."""
    d = tmp_path_factory.mktemp("media")
    h264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    mkv = make(d / "clip.mkv", *PICTURE, *TONE, *h264)
    cover = make(d / "cover.png", "-f", "lavfi", "-i", "color=red:size=64x64", "-frames:v", "1")
    return {
        "mkv": mkv,
        "webm": make(d / "clip.webm", "-i", mkv, "-c:v", "libvpx-vp9", "-cpu-used", "8", "-c:a", "libopus"),
        "avi": make(d / "old.avi", "-i", mkv, "-c:v", "mpeg4", "-c:a", "libmp3lame"),
        "gif": make(d / "odd.gif", "-f", "lavfi", "-i", "testsrc=size=321x181:rate=10:duration=1"),
        "tall": make(d / "tall.mkv", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=25:duration=1", *h264),
        "ten": make(d / "ten.mkv", *PICTURE, "-c:v", "libx264", "-pix_fmt", "yuv420p10le"),
        "silent": make(d / "silent.mkv", *PICTURE, "-c:v", "libx264"),
        "mono": make(d / "mono.wav", *TONE, "-ac", "1"),
        "song": make(d / "song.mp3", *TONE, "-i", cover, "-map", "0:a", "-map", "1:v", "-c:v", "png",
                     "-disposition:v", "attached_pic"),
        "picture": cover,
    }


VIDEO = {"mp4": {"h264"}, "mov": {"h264"}, "mkv": {"h264", "vp9", "mpeg4"}, "webm": {"vp9"}, "gif": {"gif"}}
AUDIO = {"mp3": "mp3", "m4a": "aac", "wav": "pcm_s16le", "flac": "flac", "ogg": "opus"}


@pytest.mark.parametrize("ext", CONVERT_FORMATS.values())
@pytest.mark.parametrize("source", ["mkv", "webm", "avi"])
def test_every_format_from_every_kind_of_video(media, tmp_path, source, ext):
    seen = []
    out = Converter(ConvertJob(media[source], ext, convert_qualities(ext)[0], str(tmp_path)),
                    on_progress=lambda p, s: seen.append(p)).run()
    assert os.path.basename(out) == os.path.splitext(os.path.basename(media[source]))[0] + "." + ext
    made = info(out)
    if ext in AUDIO:
        assert made.video is None and made.audio == AUDIO[ext]
    else:
        assert made.video in VIDEO[ext]
        assert bool(made.audio) == (ext != "gif")
    assert abs(made.duration - 2) < 0.3
    assert seen[-1] == 100 and all(-1 <= p <= 100 for p in seen)


def test_a_stream_the_new_format_can_hold_is_not_encoded_again(media, tmp_path):
    log = []
    Converter(ConvertJob(media["mkv"], "mp4", "Original", str(tmp_path)), on_log=log.append).run()
    assert "-c:v copy" in log[0] and "-c:a copy" in log[0]


def test_ten_bit_h264_becomes_playable_in_mp4(media, tmp_path):
    out = Converter(ConvertJob(media["ten"], "mp4", "Original", str(tmp_path))).run()
    assert info(media["ten"]).video == "h264-other" and info(out).video == "h264"


@pytest.mark.parametrize("source,quality,size", [
    ("mkv", "Original", (640, 360)), ("mkv", "1080p", (640, 360)),      # never made bigger
    ("tall", "360p", (360, 640)),
])
def test_picture_size_kept(media, tmp_path, source, quality, size):
    out = Converter(ConvertJob(media[source], "mp4", quality, str(tmp_path))).run()
    assert picture_size(out) == size


def test_smaller_picture_wide_tall_and_odd(tmp_path):
    wide = make(tmp_path / "wide.mkv", "-f", "lavfi", "-i", "testsrc=size=1280x720:duration=0.4", "-c:v", "libx264")
    tall = make(tmp_path / "tall.mkv", "-f", "lavfi", "-i", "testsrc=size=720x1280:duration=0.4", "-c:v", "libx264")
    assert picture_size(Converter(ConvertJob(wide, "webm", "480p", str(tmp_path))).run()) == (854, 480)
    assert picture_size(Converter(ConvertJob(tall, "webm", "480p", str(tmp_path))).run()) == (480, 854)


def test_av1_can_be_read(tmp_path):
    """The app's own 1440p and 4K downloads: the shipped ffmpeg needs dav1d for them."""
    src = make(tmp_path / "av1.mkv", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=1",
               "-c:v", "libaom-av1", "-cpu-used", "8", "-pix_fmt", "yuv420p")
    assert info(Converter(ConvertJob(src, "mp4", "Original", str(tmp_path))).run()).video == "h264"


def test_language_tags_with_a_dash(tmp_path):
    src = make(tmp_path / "pt.mkv", *PICTURE, *TONE, "-c:v", "libx264", "-c:a", "aac",
               "-metadata:s:v", "language=zh-Hans", "-metadata:s:a", "language=pt-BR")
    made = info(src)
    assert made.video and made.audio == "aac"


def test_a_playlist_never_pulls_in_other_files(media, tmp_path):
    ts = make(tmp_path / "private.ts", "-i", media["mkv"], "-c", "copy")
    fake = tmp_path / "video.m3u8"
    fake.write_text(f"#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\n{os.path.basename(ts)}\n#EXT-X-ENDLIST\n")
    listing = tmp_path / "video.mp4"
    listing.write_text("ffconcat version 1.0\nfile private.ts\n")
    for path in (fake, listing):
        with pytest.raises(RuntimeError, match="Not a video"):
            Converter(ConvertJob(str(path), "mp4", "Original", str(tmp_path / "out"))).run()


def test_gif_with_odd_size_to_mp4(media, tmp_path):
    out = Converter(ConvertJob(media["gif"], "mp4", "Original", str(tmp_path))).run()
    assert info(out).video == "h264" and picture_size(out) == (320, 180)


def test_gif_length_and_start(media, tmp_path):
    out = Converter(ConvertJob(media["mkv"], "gif", "320 px", str(tmp_path), gif_fps=10,
                               gif_start=0.5, gif_duration=1)).run()
    assert abs(info(out).duration - 1) < 0.15 and picture_size(out) == (320, 180)


@pytest.mark.parametrize("quality", ["320 kbps", "128 kbps"])
def test_mono_sound_to_ogg(media, tmp_path, quality):
    assert info(Converter(ConvertJob(media["mono"], "ogg", quality, str(tmp_path))).run()).audio == "opus"


def test_song_with_a_cover(media, tmp_path):
    assert info(Converter(ConvertJob(media["song"], "wav", "", str(tmp_path))).run()).audio == "pcm_s16le"
    with pytest.raises(RuntimeError, match="only sound"):       # the cover is not a video
        Converter(ConvertJob(media["song"], "mp4", "Original", str(tmp_path))).run()


@pytest.mark.parametrize("source,ext,message", [
    ("silent", "mp3", "no sound"), ("picture", "mp4", "Not a video"), ("text", "mp4", "Not a video"),
])
def test_clear_errors_and_nothing_left_behind(media, tmp_path, source, ext, message):
    text = tmp_path / "text.mp4"
    text.write_text("hello")
    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match=message):
        Converter(ConvertJob(media.get(source, str(text)), ext, "", str(out))).run()
    assert os.listdir(out) == []


def test_same_format_same_folder_keeps_the_source(tmp_path):
    src = make(tmp_path / "it's 100% [ok] é, a;b.mp3", *TONE)
    before = open(src, "rb").read()
    out = Converter(ConvertJob(src, "mp3", "128 kbps", str(tmp_path))).run()
    assert out.endswith(" (1).mp3") and open(src, "rb").read() == before


def test_cancel_stops_ffmpeg_and_leaves_nothing(tmp_path):
    src = make(tmp_path / "long.mkv", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=60",
               "-c:v", "libx264", "-preset", "ultrafast")
    out = tmp_path / "out"
    c = Converter(ConvertJob(src, "webm", "Original", str(out)))
    failed = []

    def work():
        try:
            c.run()
        except RuntimeError as e:
            failed.append(str(e))
    t = threading.Thread(target=work)
    t.start()
    time.sleep(1.5)
    assert t.is_alive()
    c.cancel()
    t.join(5)
    assert not t.is_alive() and failed == ["Cancelled"] and os.listdir(out) == []


def test_files_in_the_link_field(tmp_path):
    a, b = tmp_path / "a b.mp4", tmp_path / "c.mp3"
    a.write_text("x")
    b.write_text("x")
    assert local_files(str(a)) == [str(a)]                       # spaces, no quotes
    assert local_files(f'"{a}"') == [str(a)]                     # Windows "Copy as path"
    assert local_files(files_text([str(a), str(b)])) == [str(a), str(b)]
    assert local_files("") == [] and local_files("saturn") == []
    assert local_files("https://youtu.be/x") == []
    assert local_files(f'https://youtu.be/x "{a}"') == []        # links and files don't mix
    assert local_files(str(tmp_path)) == []                      # a folder


def test_file_picker_offers_every_format_it_makes():
    assert set(CONVERT_FORMATS.values()) <= set(INPUT_EXTS)
