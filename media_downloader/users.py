"""ACTIVE USERS: how many computers have the app installed right now.

Each computer counts once: its id is an anonymous hash of the system's machine id, so
installing the app again on the same computer doesn't add a second user. The id is sent
when the app starts and when Info opens (that also brings back the number), and removed
when the app is uninstalled. Nothing else is sent.
The counter is the small Cloudflare Worker in counter/ (deployed by GitHub Actions).
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request

# where counter/ is online; VRG_USERS_URL overrides it (tests), "" turns the feature off
ONLINE = "https://very-rare-grabber-users.veryraregrabber.workers.dev"   # counter/, on Cloudflare
URL = os.environ.get("VRG_USERS_URL", ONLINE)
TIMEOUT = 5


def enabled() -> bool:
    return URL.startswith(("https://", "http://127.0.0.1"))


def user_id() -> str:
    """Same answer on every start and every reinstall on this computer."""
    raw = b""
    try:
        from PySide6.QtCore import QSysInfo
        raw = bytes(QSysInfo.machineUniqueId())
    except Exception:  # noqa: BLE001
        pass
    if not raw:     # no machine id: a random one kept in the app's settings
        from PySide6.QtCore import QSettings
        import uuid
        s = QSettings("VeryRareGrabber", "VeryRareGrabber")
        raw = str(s.value("users/id", "")).encode()
        if not raw:
            raw = uuid.uuid4().hex.encode()
            s.setValue("users/id", raw.decode())
    return hashlib.sha256(b"very-rare-grabber/" + raw).hexdigest()[:32]


def _post(path: str) -> int | None:
    if not enabled():
        return None
    req = urllib.request.Request(
        URL.rstrip("/") + path, data=json.dumps({"id": user_id()}).encode(),
        headers={"content-type": "application/json", "user-agent": "VeryRareGrabber"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return int(json.load(r)["active"])
    except Exception:  # noqa: BLE001  offline, server down: the app just shows "…"
        return None


def hello() -> int | None:
    """Count this computer (once) and return how many are active, or None if offline."""
    return _post("/hello")


def bye() -> int | None:
    """Uninstall: stop counting this computer."""
    return _post("/bye")
