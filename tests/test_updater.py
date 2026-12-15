"""Self-update: GitHub release lookup, download/unpack, and the folder swap."""
import http.server
import io
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
import zipfile

import pytest

from media_downloader import updater


def _zip(files: dict[str, str], top: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            info = zipfile.ZipInfo(f"{top}/{name}")
            info.external_attr = (0o755 if name.endswith("Grabber") else 0o644) << 16
            z.writestr(info, text)
    return buf.getvalue()


@pytest.fixture()
def gh(monkeypatch):
    """A fake GitHub API + download host on localhost."""
    state = {"tag": "v9.9.9", "zip": _zip({"main.py": "print('new')\n",
                                           "media_downloader/core.py": "# new core\n"}, "owner-repo-abc123"), "build": 42,
             "digest": "sha256:" + __import__("hashlib").sha256(b"MZ!!").hexdigest()}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            if self.path.endswith("/releases/latest"):
                body = json.dumps({"tag_name": state["tag"], "body": "notes",
                                   "zipball_url": f"{base}/src.zip",
                                   "assets": [{"name": f"VeryRareGrabber-{updater.platform_tag()}.zip",
                                               "browser_download_url": f"{base}/app.zip", "size": 1},
                                              {"name": "VeryRareGrabber-Setup.exe",
                                               "browser_download_url": f"{base}/setup.exe", "size": 4,
                                               "digest": state["digest"]},
                                              {"name": f"build-{updater.platform_tag()}.txt",
                                               "browser_download_url": f"{base}/build.txt"}]}).encode()
            elif self.path == "/setup.exe":
                body = b"MZ!!"
            elif self.path == "/build.txt":
                body = str(state["build"]).encode()
            elif self.path == "/src.zip":
                body = state["zip"]
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = socketserver.TCPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(updater, "API", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setenv("VRG_REPO", "someone/very-rare-grabber")
    yield state
    srv.shutdown()


def test_versions():
    assert updater.parse_version("v1.2.10") > updater.parse_version("1.2.9")
    assert updater.parse_version("v1.0.0") == updater.parse_version("1.0")+(0,)


def test_not_configured(monkeypatch):
    monkeypatch.delenv("VRG_REPO", raising=False)
    monkeypatch.setattr(updater, "REPO", "OWNER/very-rare-grabber")
    with pytest.raises(updater.UpdateError):
        updater.check()


def test_check_and_download_source(gh, tmp_path):
    assert updater.check("9.9.9") is None
    info = updater.check("1.0.0")
    assert info["version"] == "9.9.9" and info["url"].endswith("/src.zip")
    seen = []
    root = updater.download(info, lambda d, t: seen.append((d, t)))
    assert open(os.path.join(root, "main.py")).read() == "print('new')\n"
    assert seen and seen[-1][0] == seen[-1][1]
    # source install: files copied over, extra files (like .venv) kept
    app = tmp_path / "app"
    (app / "media_downloader").mkdir(parents=True)
    (app / "main.py").write_text("old")
    (app / ".venv").mkdir()
    updater._copy_source(root, str(app))
    assert (app / "main.py").read_text() == "print('new')\n"
    assert (app / ".venv").is_dir()


def test_bad_zip_rejected(gh):
    gh["zip"] = _zip({"readme.txt": "hi"}, "x")
    with pytest.raises(updater.UpdateError):
        updater.download(updater.check("1.0.0"))


@pytest.mark.skipif(os.name == "nt", reason="posix swap script")
def test_frozen_swap_script(tmp_path):
    root = tmp_path / "VeryRareGrabber"
    root.mkdir()
    (root / "VeryRareGrabber").write_text("#!/bin/sh\necho started > \"$(dirname \"$0\")/../ran\"\n")
    (root / "VeryRareGrabber").chmod(0o755)
    new = tmp_path / "VeryRareGrabber.new"
    new.mkdir()
    (new / "VeryRareGrabber").write_text("#!/bin/sh\necho new > \"$(dirname \"$0\")/../ran\"\n")
    (new / "VeryRareGrabber").chmod(0o755)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
    updater._schedule_swap(str(root), str(new), p.pid)
    p.wait()
    deadline = time.time() + 10
    while not (tmp_path / "ran").exists() and time.time() < deadline:
        time.sleep(0.1)
    assert (tmp_path / "ran").read_text().strip() == "new"
    assert not new.exists() and not (tmp_path / "VeryRareGrabber.old").exists()


def test_same_version_newer_build(gh, monkeypatch):
    """Every push re-publishes v1.0.0: a built app still sees the newer build."""
    gh["tag"] = "v1.0.0"
    monkeypatch.setattr(updater, "frozen", lambda: True)
    info = updater.check("1.0.0", build=41)
    assert info and info["build"] == 42 and info["url"].endswith("/app.zip")
    assert "build 42" in info["label"]
    assert updater.check("1.0.0", build=42) is None
    assert updater.check("1.0.0", build=0) is None      # not a release build: never nags


def test_setup_install_updates_with_setup(gh, monkeypatch):
    """A copy installed by the Windows Setup updates by running the new Setup."""
    gh["tag"] = "v1.0.0"
    monkeypatch.setattr(updater, "frozen", lambda: True)
    monkeypatch.setattr(updater, "setup_installed", lambda root=None: True)
    info = updater.check("1.0.0", build=41)
    assert info["kind"] == "setup" and info["url"].endswith("/setup.exe")
    path = updater.download(info)
    assert path.endswith("VeryRareGrabber-Setup.exe") and open(path, "rb").read() == b"MZ!!"


def test_setup_update_starts_setup_directly(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(updater, "_start", lambda cmd, cwd: started.append((cmd, cwd)))
    setup = str(tmp_path / "VeryRareGrabber-Setup.exe")
    assert updater._schedule_setup(str(tmp_path), setup, 1234) == setup
    cmd, cwd = started[0]
    assert cmd[0] == setup and "/VERYSILENT" in cmd and "/FROMAPP=1" in cmd   # no helper script
    assert cwd == str(tmp_path)


def test_cleanup_temp_keeps_recent(tmp_path, monkeypatch):
    import os
    import tempfile
    import time
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    old, new, other = tmp_path / "vrg_update_old", tmp_path / "vrg_update_new", tmp_path / "keep_me"
    for d in (old, new, other):
        d.mkdir()
        (d / "f").write_text("x")
    past = time.time() - 7200
    os.utime(old, (past, past))
    os.utime(other, (past, past))
    updater.cleanup_temp()
    assert not old.exists() and new.exists() and other.exists()


def test_damaged_update_is_never_run(gh, monkeypatch):
    gh["tag"] = "v1.0.0"
    gh["digest"] = "sha256:" + "0" * 64
    monkeypatch.setattr(updater, "frozen", lambda: True)
    monkeypatch.setattr(updater, "setup_installed", lambda root=None: True)
    info = updater.check("1.0.0", build=41)
    with pytest.raises(updater.UpdateError, match="damaged"):
        updater.download(info)


def test_only_https_links():
    with pytest.raises(updater.UpdateError):
        updater._get("file:///etc/passwd")
    with pytest.raises(updater.UpdateError):
        updater._get("http://example.com/x")
