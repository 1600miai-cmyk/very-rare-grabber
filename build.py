"""Build a standalone app with PyInstaller (run on the OS you're building for).

    pip install -r requirements-build.txt
    python build.py

Output: dist/VeryRareGrabber/ (Windows/Linux) or dist/VeryRareGrabber.app (macOS),
plus a zip of it in dist/. ffmpeg and Deno are bundled, so nothing else is needed.
"""
import os
import shutil
import sys

import PyInstaller.__main__

ROOT = os.path.dirname(os.path.abspath(__file__))
sep = os.pathsep

import imageio_ffmpeg  # noqa: E402
import deno  # noqa: E402

ffmpeg_src = imageio_ffmpeg.get_ffmpeg_exe()
deno_src = deno.find_deno_bin()
ff_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
dn_name = "deno.exe" if os.name == "nt" else "deno"

# Stage binaries with stable names so the app finds them at <bundle>/bin/
stage = os.path.join(ROOT, "build", "bin")
os.makedirs(stage, exist_ok=True)
shutil.copy2(ffmpeg_src, os.path.join(stage, ff_name))
shutil.copy2(deno_src, os.path.join(stage, dn_name))

args = [
    os.path.join(ROOT, "main.py"),
    "--name", "VeryRareGrabber",
    "--noconfirm",
    "--windowed",
    "--onedir",
    "--add-binary", f"{os.path.join(stage, ff_name)}{sep}bin",
    "--add-binary", f"{os.path.join(stage, dn_name)}{sep}bin",
    "--collect-data", "yt_dlp_ejs",
    "--collect-submodules", "yt_dlp",
    "--add-data", f"{os.path.join(ROOT, 'media_downloader', 'fonts')}{sep}media_downloader/fonts",
    "--add-data", f"{os.path.join(ROOT, 'media_downloader', 'kit')}{sep}media_downloader/kit",
    "--add-data", f"{os.path.join(ROOT, 'media_downloader', 'sounds')}{sep}media_downloader/sounds",
    "--add-data", f"{os.path.join(ROOT, 'media_downloader', 'media')}{sep}media_downloader/media",
    "--exclude-module", "tkinter",
    # binaries are staged in bin/ above; skip the duplicate copies these packages carry
    "--exclude-module", "imageio_ffmpeg",
    "--exclude-module", "deno",
]
for asset in ("icon.png", "cursor.png"):
    path = os.path.join(ROOT, "media_downloader", asset)
    if os.path.exists(path):
        args += ["--add-data", f"{path}{sep}media_downloader"]
# the app's icon (exe / .app / taskbar)
_icon = os.path.join(ROOT, "media_downloader", "icon.icns" if sys.platform == "darwin" else "icon.ico")
if os.path.exists(_icon) and sys.platform in ("win32", "darwin"):
    args += ["--icon", _icon]
if sys.platform == "darwin":
    args += ["--osx-bundle-identifier", "local.veryraregrabber"]

PyInstaller.__main__.run(args)

dist = os.path.join(ROOT, "dist")
target = "VeryRareGrabber.app" if sys.platform == "darwin" else "VeryRareGrabber"
plat = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
archive = shutil.make_archive(os.path.join(dist, f"VeryRareGrabber-{plat}"), "zip", dist, target)
print("Built:", archive)
