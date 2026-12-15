"""Self-update from GitHub Releases.

check()    asks GitHub for the latest release of REPO and compares its tag (v1.2.3)
           with this copy's __version__.
download() fetches the right file: the built app zip for this OS when running the
           .exe/.app, else the source zip, and unpacks it in a temp folder.
apply()    swaps the new files in and restarts the app. A built app can't overwrite
           itself while running, so a small detached script waits for the app to quit,
           moves the old folder aside, moves the new one in and starts it.

Your downloads and settings are never touched.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

from . import __build__, __version__
from .uninstall import APP_EXE, install_root, looks_like_install


def child_env() -> dict:
    """Environment for the restarted app: without the scale this copy worked out for itself."""
    env = dict(os.environ)
    for name in ("QT_SCALE_FACTOR", "VRG_SCALE_SET", "VRG_HANDOFF", "VRG_REOPEN_SETTINGS"):
        env.pop(name, None)
    return env

# GitHub "owner/name" the app updates from. VRG_REPO overrides it (handy for testing).
REPO = "1600miai-cmyk/very-rare-grabber"
API = "https://api.github.com"
UA = "VeryRareGrabber-updater"


class UpdateError(Exception):
    pass


def repo() -> str:
    return os.environ.get("VRG_REPO", REPO)


def configured() -> bool:
    return bool(re.fullmatch(r"[\w.-]+/[\w.-]+", repo())) and not repo().startswith("OWNER/")


def parse_version(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag or "")
    return tuple(int(n) for n in nums[:3]) or (0,)


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def platform_tag() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def _context():
    try:
        import certifi  # shipped with yt-dlp[default]
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


def _get(url: str, accept: str = "application/vnd.github+json", timeout: float = 20):
    # only HTTPS (plain http just for the local test server): no file:// or other schemes
    if not (url.startswith("https://") or url.startswith("http://127.0.0.1:")):
        raise UpdateError("Refusing a non-HTTPS update link")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    return urllib.request.urlopen(req, timeout=timeout, context=_context())


def current_label(version: str = __version__, build: int = __build__) -> str:
    return f"v{version}" + (f" build {build}" if build else "")


def _remote_build(rel: dict) -> int:
    """Build number of this OS's files in the release (CI uploads build-<os>.txt)."""
    a = next((a for a in rel.get("assets", []) if a.get("name") == f"build-{platform_tag()}.txt"), None)
    if not a:
        return 0
    try:
        with _get(a["browser_download_url"], accept="application/octet-stream") as r:
            return int(r.read(32).decode("ascii", "ignore").strip() or 0)
    except (OSError, ValueError):
        return 0


def check(current: str = __version__, build: int | None = None) -> dict | None:
    """Return info about a newer release, or None if this copy is up to date.

    Newer = a higher version tag, or (built app) the same tag rebuilt with a higher
    build number, since every push to main re-publishes the current version.
    """
    build = __build__ if build is None else build
    if not configured():
        raise UpdateError("Updates aren't set up yet")
    try:
        with _get(f"{API}/repos/{repo()}/releases/latest") as r:
            rel = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("No release online yet") from None
        if e.code == 403:
            raise UpdateError("GitHub is busy, try again later") from None
        raise UpdateError(f"GitHub said {e.code}") from None
    except OSError:
        raise UpdateError("No internet connection") from None
    tag = rel.get("tag_name", "")
    newer_tag = parse_version(tag) > parse_version(current)
    remote_build = 0
    if frozen() and not newer_tag:
        remote_build = _remote_build(rel)
        if not (build and remote_build > build):
            return None
    elif not newer_tag:
        return None
    want = f"{APP_EXE}-{platform_tag()}.zip"
    kind = "zip"
    if frozen() and setup_installed():
        # installed with the Windows Setup: update by running the new Setup silently
        # (it closes the app, replaces every file with retries and keeps the uninstaller)
        want, kind = f"{APP_EXE}-Setup.exe", "setup"
    asset = next((a for a in rel.get("assets", []) if a.get("name") == want), None)
    if frozen():
        if not asset:
            raise UpdateError(f"Version {tag} has no {platform_tag()} build yet")
        url, size = asset["browser_download_url"], asset.get("size", 0)
        digest = str(asset.get("digest") or "")
        sha256 = digest[7:].lower() if digest.startswith("sha256:") else ""
    else:
        url, size, sha256 = rel.get("zipball_url"), 0, ""
    version = tag.lstrip("v")
    return {"version": version, "tag": tag, "url": url, "size": size, "build": remote_build, "kind": kind,
            "sha256": sha256,
            "label": current_label(version, remote_build),
            "notes": (rel.get("body") or "").strip()}


def setup_installed(root: str | None = None) -> bool:
    """True when this copy was installed by the Windows Setup (its uninstaller is there)."""
    root = root or install_root()
    return os.name == "nt" and os.path.isfile(os.path.join(root, "unins000.exe"))


def download(info: dict, progress=lambda done, total: None) -> str:
    """Download and unpack the update. Returns the folder holding the new app
    (or, for a Setup update, the downloaded Setup .exe)."""
    work = tempfile.mkdtemp(prefix="vrg_update_")
    setup = info.get("kind") == "setup"
    zpath = os.path.join(work, f"{APP_EXE}-Setup.exe" if setup else "update.zip")
    try:
        with _get(info["url"], accept="application/octet-stream", timeout=60) as r, \
                open(zpath, "wb") as f:
            total = int(r.headers.get("Content-Length") or info.get("size") or 0)
            done = 0
            h = hashlib.sha256()
            while chunk := r.read(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                progress(done, total)
    except OSError as e:
        raise UpdateError(f"Download failed: {e}") from None
    # GitHub publishes each file's SHA-256: a damaged or swapped download is never run
    want = info.get("sha256")
    if want and h.hexdigest() != want:
        shutil.rmtree(work, ignore_errors=True)
        raise UpdateError("The update file is damaged, try again")
    if setup:
        return zpath
    out = os.path.join(work, "new")
    _unzip(zpath, out)
    os.remove(zpath)
    return _new_root(out)


def _unzip(zpath: str, out: str):
    if sys.platform == "darwin" and shutil.which("ditto"):
        # ditto keeps the .app's symlinks and permissions
        subprocess.run(["ditto", "-x", "-k", zpath, out], check=True)
        return
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            dest = os.path.realpath(os.path.join(out, m.filename))
            if not dest.startswith(os.path.realpath(out) + os.sep):
                raise UpdateError("Bad update file")
            z.extract(m, out)
            mode = (m.external_attr >> 16) & 0o777
            if mode:
                os.chmod(dest, mode)


def _new_root(out: str) -> str:
    """The unpacked app folder: VeryRareGrabber/, VeryRareGrabber.app, or the source folder."""
    entries = [e for e in os.listdir(out) if not e.startswith(("__MACOSX", "."))]
    if len(entries) == 1 and os.path.isdir(os.path.join(out, entries[0])):
        root = os.path.join(out, entries[0])
    else:
        root = out
    if frozen():
        ok = root.endswith(".app") or any(
            os.path.isfile(os.path.join(root, n)) for n in (APP_EXE, APP_EXE + ".exe"))
    else:
        ok = os.path.isfile(os.path.join(root, "main.py")) and \
            os.path.isfile(os.path.join(root, "media_downloader", "core.py"))
    if not ok:
        raise UpdateError("The update doesn't look like this app")
    return root


def apply(new_root: str, pid: int | None = None) -> None:
    """Install the unpacked update and restart. Call QApplication.quit() right after."""
    root = install_root()
    if not looks_like_install(root):
        raise UpdateError(f"Can't update this folder automatically:\n{root}")
    if not frozen():
        _copy_source(new_root, root)
        _start([sys.executable, os.path.join(root, "main.py")], root)
        return
    if new_root.lower().endswith(".exe"):
        _schedule_setup(root, new_root, pid or os.getpid())
        return
    # stage next to the app first, so the final swap is a quick rename on the same drive
    staged = root.rstrip("\\/") + ".new"
    shutil.rmtree(staged, ignore_errors=True)
    try:
        shutil.move(new_root, staged)
    except OSError as e:
        raise UpdateError(f"Can't write next to the app: {e}") from None
    _schedule_swap(root, staged, pid or os.getpid())


def _copy_source(src: str, dst: str):
    """Source install: copy the new files over the old ones (keeps .venv and anything extra)."""
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        rel = os.path.relpath(base, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for name in files:
            shutil.copy2(os.path.join(base, name), os.path.join(dst, rel, name))


def _start(cmd: list[str], cwd: str):
    kw = {"cwd": cwd, "env": child_env(), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
          "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)


def _schedule_setup(root: str, setup: str, pid: int) -> str:
    """Windows Setup install: start the new Setup silently and let the app quit. Setup waits
    for the app to close (its VeryRareGrabberRunning mutex), installs, then reopens it.
    No helper scripts: a downloaded program run by a hidden batch file looks like malware
    to antivirus heuristics."""
    _start([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/NOCANCEL", "/FROMAPP=1"],
           os.path.dirname(setup))
    return setup


def cleanup_temp() -> None:
    """Remove what earlier updates left in the temp folder (old Setup downloads)."""
    import time
    tmp = tempfile.gettempdir()
    try:
        names = os.listdir(tmp)
    except OSError:
        return
    for name in names:
        if not name.startswith(("vrg_update_", "mdl_")):
            continue
        path = os.path.join(tmp, name)
        try:
            if time.time() - os.path.getmtime(path) < 3600:
                continue                                   # maybe still in use
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass


def _schedule_swap(root: str, new_root: str, pid: int) -> str:
    old = root.rstrip("\\/") + ".old"
    if os.name == "nt":
        exe = os.path.join(root, APP_EXE + ".exe")
        script = os.path.join(tempfile.gettempdir(), f"vrg_update_{pid}.bat")
        sys32 = r"%SystemRoot%\System32"
        ping = f"{sys32}\\PING.EXE -n 2 127.0.0.1 >nul"
        with open(script, "w", encoding="mbcs", errors="replace") as f:
            f.write(
                "@echo off\r\n"
                ":wait\r\n"
                f'{sys32}\\tasklist.exe /NH /FI "PID eq {pid}" 2>nul | {sys32}\\find.exe " {pid} " >nul '
                f"&& ({ping} & goto wait)\r\n"
                f"{ping}\r\n"
                f'if exist "{old}" rmdir /s /q "{old}"\r\n'
                "set n=0\r\n"
                ":move\r\n"
                f'move "{root}" "{old}" >nul 2>&1 && goto moved\r\n'
                f'set /a n+=1\r\n'
                f'if "!n!"=="30" (start "" "{exe}" & goto end)\r\n'
                f"{ping} & goto move\r\n"
                ":moved\r\n"
                "set m=0\r\n"
                ":movein\r\n"
                f'move "{new_root}" "{root}" >nul 2>&1 && goto moved_in\r\n'
                "set /a m+=1\r\n"
                f'if not "!m!"=="30" ({ping} & goto movein)\r\n'
                f'move "{old}" "{root}" >nul\r\n'
                f'start "" "{exe}" & goto end\r\n'
                ":moved_in\r\n"
                # keep the Windows installer's uninstaller with the new files
                f'copy /y "{old}\\unins*.*" "{root}\\" >nul 2>&1\r\n'
                f'start "" "{exe}"\r\n'
                f'rmdir /s /q "{old}"\r\n'
                ":end\r\n"
                'del "%~f0"\r\n'
            )
        subprocess.Popen(["cmd", "/v:on", "/c", script], cwd=tempfile.gettempdir(), env=child_env(),
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True)
        return script
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"  # noqa: E731
    if root.endswith(".app"):
        launch = f"open {q(root)}"
    else:
        launch = f"nohup {q(os.path.join(root, APP_EXE))} >/dev/null 2>&1 &"
    script = os.path.join(tempfile.gettempdir(), f"vrg_update_{pid}.sh")
    with open(script, "w", encoding="utf-8") as f:
        f.write(
            "#!/bin/sh\n"
            f"while kill -0 {pid} 2>/dev/null; do sleep 1; done\n"
            f"rm -rf {q(old)}\n"
            f"mv {q(root)} {q(old)} || exit 1\n"
            f"if mv {q(new_root)} {q(root)}; then rm -rf {q(old)}; else mv {q(old)} {q(root)}; fi\n"
            f"{launch}\n"
            'rm -f "$0"\n'
        )
    os.chmod(script, 0o700)
    subprocess.Popen(["/bin/sh", script], cwd=tempfile.gettempdir(), env=child_env(), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return script
