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
        # _internal: the app's own folder, not a shared one the program was moved into
        return os.path.isdir(os.path.join(root, "_internal")) and any(os.path.isfile(os.path.join(root, n)) for n in (APP_EXE, APP_EXE + ".exe"))
    return (os.path.isfile(os.path.join(root, "main.py"))
            and os.path.isfile(os.path.join(root, "media_downloader", "core.py")))


def schedule_removal(root: str, pid: int | None = None, verify: bool = True) -> str:
    """Write and start a detached script that waits for `pid` to exit, then deletes `root`.

    Returns the script path. Raises ValueError if `root` doesn't look like the app.
    """
    if verify and not looks_like_install(root):
        raise ValueError(f"Refusing to delete {root!r}: it doesn't look like this app's folder.")
    pid = pid or os.getpid()
    unins = os.path.join(root, "unins000.exe")
    if os.name == "nt" and os.path.isfile(unins):
        # installed with the Setup: its own uninstaller removes the files, shortcuts and the
        # "Apps" entry. It waits for this app to close (its mutex), so no helper script.
        subprocess.Popen([unins, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FROMAPP=1"],
                         cwd=tempfile.gettempdir(),
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True)
        return unins
    if os.name == "nt":
        script = os.path.join(tempfile.gettempdir(), f"vrg_uninstall_{pid}.bat")
        sys32 = r"%SystemRoot%\System32"
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "@echo off\r\n"
                "%SystemRoot%\\System32\\chcp.com 65001 >nul\r\n"     # accents in the user's folder name
                # wait for the app to exit (full paths: Git's find.exe etc. must not be used;
                # ping instead of timeout, which fails without a console)
                ":wait\r\n"
                f'{sys32}\\tasklist.exe /NH /FI "PID eq {pid}" 2>nul | {sys32}\\find.exe " {pid} " >nul '
                f'&& ({sys32}\\PING.EXE -n 2 127.0.0.1 >nul & goto wait)\r\n'
                f'{sys32}\\PING.EXE -n 2 127.0.0.1 >nul\r\n'
                # a plain copy (zip): delete the folder, retrying while files are still locked
                "set n=0\r\n"
                ":del\r\n"
                f'if exist "{root}" rmdir /s /q "{root}" 2>nul\r\n'
                f'if exist "{root}" (set /a n+=1 & if not "!n!"=="30" ({sys32}\\PING.EXE -n 2 127.0.0.1 >nul & goto del))\r\n'
                # the second name is the one used up to 2.1.1
                + "".join(f'del "{place}\\{name}.lnk" 2>nul\r\n'
                          for place in (r"%APPDATA%\Microsoft\Windows\Start Menu\Programs", r"%USERPROFILE%\Desktop")
                          for name in ("Rare Grabber", "Very Rare Grabber")) +
                ":end\r\n"
                'del "%~f0"\r\n'
            )
        subprocess.Popen(["cmd", "/v:on", "/c", script], cwd=tempfile.gettempdir(),
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True)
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
