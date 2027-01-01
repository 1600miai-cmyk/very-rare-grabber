import io
import json

import pytest

from media_downloader import x_posts

URL = "https://x.com/someone/status/4034030001"
REFUSED = "ERROR: [twitter] 4034030001: HTTP Error 403: Forbidden"


def _video(n, host="video.twimg.com"):
    base = f"https://{host}/ext_tw_video/{n}/pu"
    return {"id": str(n), "duration": 3.0, "thumbnail_url": "https://pbs.twimg.com/a.jpg", "formats": [
        {"url": f"{base}/pl/a.m3u8", "container": "m3u8"},
        {"url": f"{base}/vid/320x180/a.mp4?tag=12", "container": "mp4", "bitrate": 320000},
        {"url": f"{base}/vid/1280x720/b.mp4?tag=12", "container": "mp4", "bitrate": 2176000}]}


def _post(*videos):
    return {"code": 200, "status": {"id": "4034030001", "text": "hello  there https://t.co/x",
                                    "author": {"name": "Some One", "screen_name": "someone"},
                                    "media": {"videos": list(videos), "all": [{"id": "photo"}, *videos]}}}


class _Ydl:
    def __init__(self, reply=None, error=REFUSED):
        self.reply, self.error, self.asked = reply, error, []

    def extract_info(self, url, download=False):
        if self.error:
            raise RuntimeError(self.error)
        return {"id": "from yt-dlp"}

    def urlopen(self, request):
        self.asked.append(request.url)
        if isinstance(self.reply, Exception):
            raise self.reply
        return io.BytesIO(json.dumps(self.reply).encode())

    def process_ie_result(self, info, download=False):
        return info


def test_fxtwitter_is_not_asked_when_x_answers():
    ydl = _Ydl(error=None)
    assert x_posts.extract_info(ydl, URL)["id"] == "from yt-dlp"
    assert ydl.asked == []


def test_refused_post_is_found_through_fxtwitter():
    ydl = _Ydl(_post(_video(7)))
    info = x_posts.extract_info(ydl, URL)
    assert ydl.asked == ["https://api.fxtwitter.com/2/status/4034030001"]
    assert info["id"] == "7" and info["title"] == "Some One - hello there"
    assert [f["height"] for f in info["formats"]] == [180, 720]


def test_link_to_one_video_of_the_post_gets_that_video():
    ydl = _Ydl(_post(_video(7), _video(8)))          # item 1 is a photo, as X counts them
    assert x_posts.extract_info(ydl, URL + "/video/3")["id"] == "8"
    assert x_posts.extract_info(ydl, URL + "/video/1")["id"] == "7"


@pytest.mark.parametrize("url, error", [
    ("https://example.com/status/1", REFUSED),                          # another site
    ("https://netflix.com/a/status/1", REFUSED),                        # ends like x.com
    (URL, "ERROR: [twitter] 4034030001: No video could be found"),      # 403 only in the post's number
])
def test_other_errors_are_left_alone(url, error):
    ydl = _Ydl(_post(_video(7)), error)
    with pytest.raises(RuntimeError, match="ERROR"):
        x_posts.extract_info(ydl, url)
    assert ydl.asked == []


def _http_error(status):
    error = RuntimeError("http")
    error.status = status
    return error


@pytest.mark.parametrize("reply, message", [
    (_post(), "No video in that X post"),
    (_post(_video(7, host="evil.example")), "No video in that X post"),  # never leaves X's servers
    (_post(_video(7, host="evil.example\\@video.twimg.com")), "No video in that X post"),
    ({"status": {"id": "1", "media": [1]}}, "try again later"),           # not the expected shape
    (_http_error(404), "private or deleted"),
    ({"code": 404}, "private or deleted"),
    (_http_error(500), "try again later"),
])
def test_clear_errors(reply, message):
    with pytest.raises(RuntimeError, match=message):
        x_posts.extract_info(_Ydl(reply), URL)
