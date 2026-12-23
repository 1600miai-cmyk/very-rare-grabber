import functools
import http.server
import os
import subprocess
import tempfile
import threading

import pytest

os.environ.setdefault("VRG_MUTE", "1")
os.environ.setdefault("VRG_USERS_URL", "")   # never count test runs
# The tests clear the app's settings, and the uninstall script deletes its shortcuts: both must
# land in a throw-away folder, never on the real ones of the person running the tests.
_HOME = tempfile.mkdtemp(prefix="vrg_tests_")
for _name in ("HOME", "USERPROFILE", "APPDATA"):
    os.environ[_name] = _HOME
try:
    from PySide6 import QtCore
except ImportError:
    pass
else:
    class _TestSettings(QtCore.QSettings):
        def __init__(self, organization: str, application: str):
            super().__init__(self.Format.IniFormat, self.Scope.UserScope, organization, application)
    QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, _HOME)
    QtCore.QSettings = _TestSettings

from media_downloader.core import find_ffmpeg

FFMPEG = find_ffmpeg()
try:  # the test clip needs an H.264 encoder; the app's own (slim) ffmpeg has none
    import imageio_ffmpeg
    CLIP_FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:  # noqa: BLE001
    CLIP_FFMPEG = FFMPEG


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Files under /slow/ trickle out, so a test can press Cancel mid-download."""

    def copyfile(self, source, outputfile):
        if not self.path.startswith("/slow/"):
            return super().copyfile(source, outputfile)
        import time
        while chunk := source.read(16 * 1024):
            outputfile.write(chunk)
            time.sleep(0.05)


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    d = tmp_path_factory.mktemp("srv")
    src = d / "clip.mp4"
    subprocess.run([CLIP_FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart",
                    str(src)], check=True)
    (d / "slow").mkdir()
    (d / "slow" / "clip.mp4").write_bytes(src.read_bytes())
    handler = functools.partial(_Handler, directory=str(d))
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    for k in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        os.environ.pop(k, None)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    yield f"http://127.0.0.1:{httpd.server_port}/clip.mp4"
    httpd.shutdown()


