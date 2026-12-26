"""Build a standalone app with PyInstaller (run on the OS you're building for).

    pip install -r requirements-build.txt
    python build.py

Output: dist/VeryRareGrabber/ (Windows/Linux) or dist/VeryRareGrabber.app (macOS),
plus a zip of it in dist/. ffmpeg and QuickJS (yt-dlp's JavaScript engine for YouTube) are
bundled, so nothing else is needed.
"""
import os
import shutil
import sys

import PyInstaller.__main__

ROOT = os.path.dirname(os.path.abspath(__file__))
sep = os.pathsep

import imageio_ffmpeg  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))
import get_qjs  # noqa: E402

# VRG_FFMPEG: the slim ffmpeg from tools/build_ffmpeg.sh (the workflow builds it); else the
# big general-purpose one from imageio-ffmpeg
ffmpeg_src = os.environ.get("VRG_FFMPEG") or imageio_ffmpeg.get_ffmpeg_exe()
print("ffmpeg:", ffmpeg_src, os.path.getsize(ffmpeg_src) // 1_000_000, "MB")
qjs_src = get_qjs.main()            # 2 MB, checksum-pinned (Deno was 100 MB)
ff_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
qjs_name = os.path.basename(qjs_src)

# Stage binaries with stable names so the app finds them at <bundle>/bin/
stage = os.path.join(ROOT, "build", "bin")
os.makedirs(stage, exist_ok=True)
shutil.copy2(ffmpeg_src, os.path.join(stage, ff_name))
shutil.copy2(qjs_src, os.path.join(stage, qjs_name))
shutil.copy2(os.path.join(os.path.dirname(qjs_src), "QUICKJS-LICENSE.txt"), stage)
shutil.copy2(os.path.join(ROOT, "tools", "FFMPEG-LICENSE.txt"), stage)

args = [
    os.path.join(ROOT, "main.py"),
    "--name", "VeryRareGrabber",
    "--noconfirm",
    "--windowed",
    "--onedir",
    "--noupx",                       # packed executables are a classic antivirus false alarm
    "--add-binary", f"{os.path.join(stage, ff_name)}{sep}bin",
    "--add-binary", f"{os.path.join(stage, qjs_name)}{sep}bin",
    "--add-data", f"{os.path.join(stage, 'QUICKJS-LICENSE.txt')}{sep}bin",
    "--add-data", f"{os.path.join(stage, 'FFMPEG-LICENSE.txt')}{sep}bin",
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
    # build tools: yt-dlp's own PyInstaller hook, and setuptools, which every start would import
    "--exclude-module", "yt_dlp.__pyinstaller",
    "--exclude-module", "setuptools",
    # Qt parts the app never uses (it has no networking, QML, OpenGL or web views)
    "--exclude-module", "PySide6.QtNetwork",
    "--exclude-module", "PySide6.QtOpenGL",
    "--exclude-module", "PySide6.QtQml",
    "--exclude-module", "PySide6.QtQuick",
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
if sys.platform == "win32":
    # name, version and publisher in the exe's properties: unlabelled executables look
    # suspicious to antivirus heuristics
    sys.path.insert(0, ROOT)
    from media_downloader import __version__
    nums = tuple(int(v) for v in __version__.split(".")) + (0,)
    version_file = os.path.join(ROOT, "build", "version_info.txt")
    with open(version_file, "w", encoding="utf-8") as f:
        f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Very Rare'),
      StringStruct('FileDescription', 'Rare Grabber'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'VeryRareGrabber'),
      StringStruct('LegalCopyright', 'Very Rare'),
      StringStruct('OriginalFilename', 'VeryRareGrabber.exe'),
      StringStruct('ProductName', 'Rare Grabber'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""")
    args += ["--version-file", version_file]

PyInstaller.__main__.run(args)


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def trim_qt(bundle: str):
    """Delete Qt files the app never loads: software OpenGL (20 MB), Qt's own translations,
    the Direct2D window backend, and plugins for touch input, SVG, TIFF, TLS and network
    status. Qt6Network / Qt6Svg go too when nothing left in the bundle links to them."""
    removed = 0
    for base, dirs, files in os.walk(bundle):
        rel = os.path.relpath(base, bundle).replace(os.sep, "/")
        if rel.endswith(("PySide6/translations", "PySide6/Qt/translations")):
            removed += sum(os.path.getsize(os.path.join(base, f)) for f in files)
            shutil.rmtree(base)
            dirs[:] = []
            continue
        for f in files:
            low = f.lower()
            plugin = "/plugins/" in f"/{rel}/"
            if (low.startswith("opengl32sw")
                    or (plugin and any(k in f"/{rel}/" for k in ("/tls/", "/networkinformation/", "/generic/")))
                    or (plugin and low.split(".")[0].lstrip("lib") in
                        ("qsvg", "qsvgicon", "qtiff", "qtga", "qwbmp", "qicns", "qpdf", "qdirect2d"))):
                path = os.path.join(base, f)
                removed += os.path.getsize(path)
                os.remove(path)
    # unused Qt libraries, only if no remaining library names them
    libs = [os.path.join(b, f) for b, _, fs in os.walk(bundle) for f in fs
            if f.lower().endswith((".dll", ".pyd", ".so", ".dylib")) or ".so." in f]
    for unused in ("Qt6Network", "Qt6Svg", "QtNetwork", "QtSvg"):
        victims = [p for p in libs if os.path.basename(p).lower().lstrip("lib").startswith(unused.lower() + ".")]
        if not victims:
            continue
        key = unused.encode()
        used = any(key in _read(p) for p in libs if p not in victims)
        if not used:
            for p in victims:
                removed += os.path.getsize(p)
                os.remove(p)
                libs.remove(p)
            print("removed", unused)
    print(f"trimmed Qt: {removed / 1e6:.1f} MB")


dist = os.path.join(ROOT, "dist")
target = "VeryRareGrabber.app" if sys.platform == "darwin" else "VeryRareGrabber"
trim_qt(os.path.join(dist, target))

plat = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
archive = shutil.make_archive(os.path.join(dist, f"VeryRareGrabber-{plat}"), "zip", dist, target)
print("Built:", archive)
