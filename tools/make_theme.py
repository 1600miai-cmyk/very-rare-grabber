"""Turn a full shell drawing (1254 x 1254 PNG, same layout as kit/layout.json) into a theme.

    python tools/make_theme.py SHELL.png media_downloader/kit            # the default theme
    python tools/make_theme.py SHELL.png media_downloader/kit/teto       # another theme

Writes shell.png (near-invisible alpha noise cleared), the four round button crops, info.png
(the top side button with the Very Rare logo) and mouth.json (the display's outline).
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUT = os.path.join(HERE, "..", "media_downloader", "kit", "layout.json")


def main(src: str, out: str):
    os.makedirs(out, exist_ok=True)
    a = np.array(Image.open(src).convert("RGBA"))
    a[a[..., 3] < 10] = 0
    im = Image.fromarray(a)
    im.save(os.path.join(out, "shell.png"), optimize=True)
    with open(LAYOUT) as f:
        layout = json.load(f)
    for name in ("minimize", "close", "stats"):
        x, y, w, h = layout[name]
        im.crop((x, y, x + w, y + h)).save(os.path.join(out, name + ".png"))
    py = sys.executable
    subprocess.check_call([py, os.path.join(HERE, "make_info_icon.py"), out])
    subprocess.check_call([py, os.path.join(HERE, "find_rings.py"), out])   # round outlines
    subprocess.check_call([py, os.path.join(HERE, "trace_mouth.py"), os.path.join(out, "shell.png"),
                           os.path.join(out, "mouth.json")])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
