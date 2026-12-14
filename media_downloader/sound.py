"""Tiny fire-and-forget sound player with no extra dependencies.

Windows: winsound (built in). macOS: afplay. Linux: paplay / aplay / ffplay if present.
Sounds are pre-mixed WAVs in sounds/ (volume and fade baked in), so nothing is adjusted here.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")


_proc: subprocess.Popen | None = None     # the long sound playing now (play_file), if any


def play(name: str) -> bool:
    return play_file(os.path.join(HERE, name + ".wav"), track=False)


def set_win_volume(v: float):
    """Windows: this app's own wave-out volume (live, affects sounds playing now)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        level = max(0, min(0xFFFF, round(v * 0xFFFF)))
        ctypes.windll.winmm.waveOutSetVolume(0, level | (level << 16))
    except Exception:  # noqa: BLE001
        pass


def stop():
    """Stop a sound started with play_file(track=True)."""
    global _proc
    try:
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(None, 0)
        elif _proc is not None and _proc.poll() is None:
            _proc.kill()
    except Exception:  # noqa: BLE001
        pass
    _proc = None


def play_file(path: str, track: bool = True) -> bool:
    """Play a WAV file in the background. track=True: it can be stopped with stop()."""
    global _proc
    if not os.path.isfile(path) or os.environ.get("VRG_MUTE"):
        return False
    try:
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
        if sys.platform == "darwin":
            cmd = ["afplay", path]
        else:
            tool = next((t for t in ("paplay", "aplay", "ffplay") if shutil.which(t)), None)
            if not tool:
                return False
            cmd = [tool, path] + (["-nodisp", "-autoexit", "-loglevel", "quiet"] if tool == "ffplay" else [])
            if tool == "aplay":
                cmd.insert(1, "-q")
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        if track:
            _proc = proc
        return True
    except Exception:  # noqa: BLE001  (a missing sound must never break a download)
        return False
