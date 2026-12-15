"""Downloads QuickJS-ng (MIT, 2 MB), the JavaScript engine yt-dlp uses for YouTube, into
media_downloader/bin/ and checks its SHA-256. build.py runs it.

    python tools/get_qjs.py
"""
import hashlib
import os
import platform
import stat
import sys
import urllib.request

VERSION = "v0.18.0"
FILES = {   # platform -> (release file, sha256)
    "windows": ("qjs-windows-x86_64.exe", "ff03398d74ea6e6bd3a8e58058f7003225abcac229d7d57775b7aaae812a49c7"),
    "linux": ("qjs-linux-x86_64", "85ded23b9fabe8c1644fc40a8d2bbdd71157affcbd807359c618cc717ee24d7d"),
    "mac-arm64": ("qjs-darwin-arm64", "91fe89916d3b0a6c01c4dc8382a99c3c1fd91ecfc214aa81ca051902bcce590d"),
    "mac-x86_64": ("qjs-darwin-x86_64", "fa2c5dc78095daff566b32fab995ced12927875253b84216b91b834af2ef2b74"),
}
LICENSE = """QuickJS-ng (https://github.com/quickjs-ng/quickjs), MIT License

Copyright (c) 2017-2024 Fabrice Bellard, Charlie Gordon
Copyright (c) 2023-2025 Ben Noordhuis, Saúl Ibarra Corretgé and the quickjs-ng contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software
and associated documentation files (the "Software"), to deal in the Software without
restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def target() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "mac-arm64" if platform.machine() == "arm64" else "mac-x86_64"
    return "linux"


def main() -> str:
    name, sha = FILES[target()]
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "media_downloader", "bin")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "qjs.exe" if sys.platform == "win32" else "qjs")
    if os.path.isfile(out):
        with open(out, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() == sha:
                return out
    url = f"https://github.com/quickjs-ng/quickjs/releases/download/{VERSION}/{name}"
    data = urllib.request.urlopen(url, timeout=120).read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"QuickJS download has the wrong checksum: {got}")
    with open(out, "wb") as f:
        f.write(data)
    os.chmod(out, os.stat(out).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    with open(os.path.join(out_dir, "QUICKJS-LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write(LICENSE)
    return out


if __name__ == "__main__":
    print(main())
