"""Self-uninstall: removes the app's own folder (and its settings) after the app quits.

Downloaded media is never touched. The folder is only removed if it really looks like
this app's install folder, so a moved/odd setup can't delete anything else.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

APP_EXE = "VeryRareGrabber"


def install_root() -> str:
    """The folder (or macOS .app bundle) that holds this copy of the app."""
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if sys.platform == "darwin" and exe_dir.endswith(os.path.join("Contents", "MacOS")):
            return os.path.dirname(os.path.dirname(exe_dir))          # …/VeryRareGrabber.app
        return exe_dir                                                  # …/VeryRareGrabber/
    # running from source: the project folder that contains main.py
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def looks_like_install(root: str) -> bool:
    root = os.path.abspath(root)
    home = os.path.abspath(os.path.expanduser("~"))
    forbidden = {os.path.abspath(os.sep), home, os.path.join(home, "Downloads"),
                 os.path.join(home, "Desktop"), os.path.join(home, "Documents")}
    if root in forbidden or len(root) < 8:
        return False
    if root.endswith(".app") and os.path.isdir(os.path.join(root, "Contents", "MacOS")):
        return True
    if getattr(sys, "frozen", False):
        return any(os.path.isfile(os.path.join(root, n)) for n in (APP_EXE, APP_EXE + ".exe"))
    return (os.path.isfile(os.path.join(root, "main.py"))
            and os.path.isfile(os.path.join(root, "media_downloader", "core.py")))


def schedule_removal(root: str, pid: int | None = None) -> str:
    """Write and start a detached script that waits for `pid` to exit, then deletes `root`.

    Returns the script path. Raises ValueError if `root` doesn't look like the app.
    """
    if not looks_like_install(root):
        raise ValueError(f"Refusing to delete {root!r}: it doesn't look like this app's folder.")
    pid = pid or os.getpid()
    if os.name == "nt":
        script = os.path.join(tempfile.gettempdir(), f"vrg_uninstall_{pid}.bat")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "@echo off\r\n"
                ":wait\r\n"
                f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && '
                "(timeout /t 1 /nobreak >nul & goto wait)\r\n"
                # installed with the setup .exe: let its uninstaller also remove shortcuts
                f'if exist "{root}\\unins000.exe" "{root}\\unins000.exe" /VERYSILENT /NORESTART\r\n'
                f'rmdir /s /q "{root}"\r\n'
                'del "%~f0"\r\n'
            )
        subprocess.Popen(["cmd", "/c", script], cwd=tempfile.gettempdir(),
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)
    else:
        script = os.path.join(tempfile.gettempdir(), f"vrg_uninstall_{pid}.sh")
        q = root.replace("'", "'\\''")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "#!/bin/sh\n"
                f"while kill -0 {pid} 2>/dev/null; do sleep 1; done\n"
                f"rm -rf '{q}'\n"
                'rm -f "$0"\n'
            )
        os.chmod(script, 0o700)
        subprocess.Popen(["/bin/sh", script], cwd=tempfile.gettempdir(),
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return script
