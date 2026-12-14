"""Windows: never run as administrator.

If the app is started elevated (for example from the installer's "Start" checkbox after the
setup ran as admin, or with "Run as administrator"), every file it downloads is owned by the
Administrators group, and Windows then asks for admin rights to delete it. So an elevated
start relaunches the app through Explorer, which starts it as the normal user, and quits.
A short-lived marker stops a loop on PCs where Explorer itself runs elevated (UAC off).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time

MARKER = os.path.join(tempfile.gettempdir(), "vrg_unelevate.marker")


def is_elevated() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def drop_admin_or_continue() -> bool:
    """Returns True if a normal-user copy was started and this one should exit now."""
    if not is_elevated() or os.environ.get("VRG_ALLOW_ADMIN"):
        return False
    try:
        if os.path.exists(MARKER) and time.time() - os.path.getmtime(MARKER) < 20:
            return False                       # we just tried: Explorer is elevated too
        with open(MARKER, "w") as f:
            f.write(str(os.getpid()))
        if getattr(sys, "frozen", False):
            target = sys.executable
        else:
            return False                       # source runs: run.bat starts it normally
        subprocess.Popen(["explorer.exe", target])
        return True
    except Exception:  # noqa: BLE001
        return False
