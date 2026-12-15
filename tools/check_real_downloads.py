"""Real downloads from YouTube, X and Instagram with every format (run by the workflow on Windows,
with the slim ffmpeg on PATH). Prints a table; exit code 1 if any download failed.

Sites sometimes refuse cloud machines ("confirm you're not a bot"), so the workflow
treats this step as a report, not a blocker.

    python tools/check_real_downloads.py OUTDIR
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from media_downloader.core import Downloader, Job, find_ffmpeg, find_js_runtime  # noqa: E402

YOUTUBE = "https://www.youtube.com/watch?v=jNQXAC9IVRw"        # "Me at the zoo", 19 s
X_POST = "https://x.com/starwars/status/665052190608723968"      # short public trailer (yt-dlp test link)
INSTAGRAM = "https://www.instagram.com/p/aye83DjauH/"              # public video (yt-dlp's own test link)

CASES = [(YOUTUBE, "mp4", "1080p"), (YOUTUBE, "webm", "720p"), (YOUTUBE, "mp3", "192 kbps"),
         (YOUTUBE, "m4a", "256 kbps"), (YOUTUBE, "wav", "Lossless (16-bit PCM)"), (YOUTUBE, "gif", "320 px"),
         (X_POST, "mp4", "720p"), (X_POST, "mp3", "192 kbps"), (X_POST, "webm", "480p"),
         (INSTAGRAM, "mp4", "720p"), (INSTAGRAM, "mp3", "192 kbps")]


def main(out: str):
    print("ffmpeg:", find_ffmpeg(), "| js:", find_js_runtime(), flush=True)
    failed = 0
    for url, ext, q in CASES:
        d = tempfile.mkdtemp(dir=out)
        t = time.time()
        try:
            path = Downloader(Job(url, ext, q, out_dir=d, gif_duration=3)).run()
            size = os.path.getsize(path)
            assert size > 1000, "empty file"
            print(f"OK    {ext:5} {q:22} {size / 1e6:7.2f} MB  {time.time() - t:5.1f}s  {os.path.basename(path)}", flush=True)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {ext:5} {q:22} {url}\n      {str(e)[:400]}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    raise SystemExit(main(sys.argv[1]))
