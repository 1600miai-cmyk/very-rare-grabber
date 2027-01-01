"""X posts without an account. X sometimes refuses visitors who aren't logged in (HTTP 403).
When it does, the public FxTwitter API (https://docs.fxembed.com) says where the post's video
is; the video itself still comes straight from X's servers.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Optional

API = "https://api.fxtwitter.com/2/status/"
USER_AGENT = "Mozilla/5.0 (compatible; video-downloader)"
TITLE_LENGTH = 72
_POST = re.compile(r"^(?:https?://)?(?:[a-z0-9-]+\.)*(?:x|twitter)\.com/"
                   r"(?:[^/?#]+|i/web)/status(?:es)?/(\d+)(?:/video/(\d+))?", re.I)
_REFUSED = re.compile(r"HTTP Error (?:401|403|429)|guest token", re.I)
_X_MEDIA = re.compile(r"https://[a-z0-9-]+\.twimg\.com/[^\\\s]*")
_SIZE = re.compile(r"/(\d+)x(\d+)/")


def extract_info(ydl, url: str, on_log: Callable[[str], None] = lambda m: None) -> dict:
    """ydl.extract_info(url), with the second way in for the X posts it is refused."""
    try:
        return ydl.extract_info(url, download=False)
    except Exception as e:
        post = _POST.match(url.strip())
        if not post or not _REFUSED.search(str(e)):
            raise
        on_log("X refused, asking FxTwitter where the video is…")
        found = _fetch_post(ydl, post[1])
        try:
            info = _to_info(found, url, int(post[2] or 1))
        except (AttributeError, KeyError, TypeError, ValueError) as odd:
            raise RuntimeError("X refused this one, try again later") from odd
        return ydl.process_ie_result(info, download=False)


def _fetch_post(ydl, post_id: str) -> dict:
    from yt_dlp.networking import Request
    try:
        with ydl.urlopen(Request(API + post_id, headers={"User-Agent": USER_AGENT})) as reply:
            post = json.loads(reply.read()).get("status")
    except Exception as e:
        if getattr(e, "status", None) in (401, 404):
            raise RuntimeError("That X post is private or deleted") from e
        raise RuntimeError("X refused this one, try again later") from e
    if not isinstance(post, dict):
        raise RuntimeError("That X post is private or deleted")
    return post


def _to_info(post: dict, url: str, number: int) -> dict:
    """The post's video as yt-dlp describes one (`number` is the 1 of .../video/1: X counts
    the photos of the post too)."""
    media = post.get("media") or {}
    videos = media.get("videos") or []
    if not videos:
        raise RuntimeError("No video in that X post")
    linked = [m.get("id") for m in (media.get("all") or [])[number - 1:number]]
    video = next((v for v in videos if v.get("id") in linked), videos[0])
    formats = [f for f in map(_to_format, video.get("formats") or []) if f]
    if not formats:
        raise RuntimeError("No video in that X post")
    author = post.get("author") or {}
    text = re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", post.get("text") or "")).strip()
    name = author.get("name") or "X"
    title = f"{name} - {text}" if text else name
    return {
        "id": str(video.get("id") or post["id"]),
        "title": title[:TITLE_LENGTH].strip(),
        "uploader": author.get("name"),
        "uploader_id": author.get("screen_name"),
        "timestamp": post.get("created_timestamp"),
        "duration": video.get("duration"),
        "thumbnail": _from_x(video.get("thumbnail_url")),
        "formats": formats,
        "extractor": "twitter",
        "extractor_key": "Twitter",
        "webpage_url": url,
    }


def _to_format(source: dict) -> Optional[dict]:
    address = _from_x(source.get("url"))
    if not address or source.get("container") != "mp4":
        return None
    size = _SIZE.search(address)
    bitrate = source.get("bitrate") or 0
    return {
        "url": address,
        "format_id": f"http-{bitrate // 1000}",
        "ext": "mp4",
        "tbr": bitrate / 1000 or None,
        "width": int(size[1]) if size else None,
        "height": int(size[2]) if size else None,
    }


def _from_x(address: Optional[str]) -> Optional[str]:
    """The address, only if it is on X's own media servers."""
    return address if address and _X_MEDIA.fullmatch(address) else None
