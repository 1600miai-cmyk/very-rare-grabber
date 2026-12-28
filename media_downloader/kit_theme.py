"""The kit's look: art and positions, fonts, and one terminal palette per theme.

set_theme() replaces THEME, ART_DIR, SCREEN, EATING and OLED, so other modules read those as
`kt.NAME` (never `from .kit_theme import NAME`). T changes in place.
"""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QPointF, QSettings
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainterPath, QPixmap

KIT = os.path.join(os.path.dirname(__file__), "kit")
ART = 1254                      # the kit is drawn on a 1254 x 1254 square
SIZE = 720                      # logical window size
S = SIZE / ART

PINK = "#ff64bd"
# The display is a terminal: outlined boxes, one phosphor colour per theme, a reverse-video
# title banner. Each theme has its own palette (the online preview uses the same values).
TERM = {
    # Default: the tube is a pale red, like the inside of the mouth (the phosphor stays mint)
    "Default": dict(bg="#1c0d15", core="#5e3448", fg="#9ff5e6", dim="#4f9d92", hi="#e3fffa",
                    line="#2f7d74", hot="#ff64bd", hot_glow="#59ff64bd", glow="#3850ffdc",
                    ok="#7dff9b", ban="#5effc9", ban_glow="#a65effc9", ban_ink="#032019",
                    box="#8c1c0d15", lit="#595effc9", panel="#1c0d15", crt=True),
    "TETO": dict(bg="#13040b", core="#3a1226", fg="#ffb8d6", dim="#a8607f", hi="#fff0f6",
                 line="#8a3d5f", hot="#5effc9", hot_glow="#595effc9", glow="#3dff78b4",
                 ok="#7dff9b", ban="#ff86b4", ban_glow="#99ff86b4", ban_ink="#2a0614",
                 box="#8c13040b", lit="#59ff86b4", panel="#1a0711", crt=True),
    # OLED: one simple rule, everything black and cyan, flat (no glow, no glass)
    "OLED": dict(bg="#000000", core="#000000", fg="#05eded", dim="#0a8e92", hi="#9ffcff",
                 line="#05eded", hot="#05eded", hot_glow="#00000000", glow="#00000000",
                 ok="#9ffcff", ban="#000000", ban_glow="#00000000", ban_ink="#05eded",
                 box="#000000", lit="#00000000", panel="#000000", crt=False),
}
T = dict(TERM["Default"])          # the current theme's palette

with open(os.path.join(KIT, "layout.json")) as _f:
    LAYOUT: dict[str, list[int]] = json.load(_f)


def px(v: float) -> int:
    return round(v * S)


# Inside the display: a tighter layout in window pixels (the display spans x 115-607, y 190-551).
# Rows sit on an even rhythm; everything snaps to whole pixels so the bitmap font stays crisp.
SCREEN_LAYOUT = {
    "title": (122, 200, 476, 28),
    "tabDownload": (122, 235, 235, 32), "tabConvert": (363, 235, 235, 32),
    "url": (122, 275, 378, 34), "paste": (506, 275, 92, 34),
    "format": (122, 314, 235, 34), "quality": (363, 314, 235, 34),
    "destination": (122, 353, 378, 34), "browse": (506, 353, 92, 34),
    "download": (122, 392, 476, 40),
    # status text sits inside the progress bar (Ready, COMPLETED !, errors); while a
    # download runs the bar is alone and just fills
    "progress": (122, 438, 476, 28),
    "filename": (132, 440, 290, 24), "stat": (400, 440, 188, 24),
    "cancel": (158, 472, 196, 34), "openFolder": (362, 472, 200, 34),
    "update": (176, 512, 160, 26),          # centred under CANCEL
    "secretClose": (126, 206, 30, 30),
    "secretVolume": (162, 208, 124, 26),
    "uninstall": (382, 512, 160, 26),       # centred under OPEN FOLDER
}
FALLBACK_FONT = "Departure Mono"   # only for the few signs the VT220 set lacks (… ↓ →)
FONT_PX = 21                       # terminal text (its dot grid is 20 per em)
TINY_PX, BIG_PX = 16, 23           # small signs; DOWNLOAD
LINK_PX = 20                       # Update / Uninstall


def load_pixel_font() -> str:
    """Glass TTY VT220 (public domain) with its scan gaps filled by tools/make_solid_font.py:
    the CRT overlay draws the scanlines."""
    here = os.path.join(os.path.dirname(__file__), "fonts")
    fams = []
    for name in ("GlassTTY-Solid.ttf", "DepartureMono-Regular.ttf"):
        fid = QFontDatabase.addApplicationFont(os.path.join(here, name))
        fams.append((QFontDatabase.applicationFontFamilies(fid) or [None])[0] if fid >= 0 else None)
    main, spare = fams
    if main and spare:
        QFont.insertSubstitution(main, spare)
    return main or spare or "Monospace"


TITLE_TEXT = "RARE GRABBER"
TITLE_BANNER_PX, TITLE_BANNER_SPACING = 25, 5   # the reverse-video title banner


def pixel_font(family: str, size: int = FONT_PX):
    f = QFont(family)
    f.setFamilies([family, FALLBACK_FONT])
    f.setPixelSize(size)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def rect(name: str) -> tuple[int, int, int, int]:
    if name in SCREEN_LAYOUT:
        return SCREEN_LAYOUT[name]
    x, y, w, h = LAYOUT[name]
    return px(x), px(y), px(w), px(h)


# ---- themes: each is a folder with its own shell drawing, round buttons and mouth outline
# (made by tools/make_theme.py); everything else (screen widgets, fonts) is shared.
THEME_DIRS = {"Default": KIT, "TETO": os.path.join(KIT, "teto"), "OLED": os.path.join(KIT, "oled")}
THEME_NAMES = {"Default": "miku", "TETO": "teto", "OLED": "miku"}
THEME = "Default"
ART_DIR = KIT


def screen_path(folder: str) -> QPainterPath:
    """The whole black mouth, in window pixels: a smooth curve through the display's outline
    (mouth.json, in kit pixels, traced from shell.png)."""
    with open(os.path.join(folder, "mouth.json")) as f:
        pts = [QPointF(x * S, y * S) for x, y in json.load(f)]
    n = len(pts)
    mid = lambda a, b: QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)  # noqa: E731
    path = QPainterPath(mid(pts[-1], pts[0]))
    for i in range(n):
        path.quadTo(pts[i], mid(pts[i], pts[(i + 1) % n]))
    path.closeSubpath()
    return path


SCREEN = screen_path(KIT)
DONE = "COMPLETED !"
EATING = "miku is eating, wait a little"   # status line while a download runs


def saved_theme() -> str:
    name = str(QSettings("VeryRareGrabber", "VeryRareGrabber").value("ui/theme", "Default"))
    return name if name in THEME_DIRS else "Default"


OLED = False


def set_theme(name: str) -> None:
    """Switch the art the next window is built with (shell, round buttons, display outline)."""
    global THEME, ART_DIR, SCREEN, EATING, OLED
    if name not in THEME_DIRS:
        name = "Default"
    THEME, ART_DIR = name, THEME_DIRS[name]
    OLED = name == "OLED"
    T.clear()
    T.update(TERM[name])
    SCREEN = screen_path(ART_DIR)
    EATING = f"{THEME_NAMES[name]} is eating, wait a little"


PREVIEW_DIM = 0.75  # how much the display darkens the thumbnail so the controls stay readable


def mix(a: QColor, b: QColor, t: float) -> QColor:
    if t <= 0:
        return QColor(a)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t), round(a.alpha() + (b.alpha() - a.alpha()) * t))


def human_size(n: int) -> str:
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n} B"


def kit_pixmap(name: str) -> QPixmap:
    """A kit image from the current theme, or the shared kit when the theme has none."""
    path = os.path.join(ART_DIR, name + ".png")
    if not os.path.exists(path):
        path = os.path.join(KIT, name + ".png")
    return QPixmap.fromImage(QImage(path))     # not QPixmap(path): Qt would also keep it in its cache


def scale_css(css: str, k: float) -> str:
    """Every px size in a style sheet times k (font sizes no smaller than 12 px)."""
    import re

    def one(m):
        n = int(m.group(2))
        if m.group(1):
            return f"{m.group(1)}{max(12, round(n * k))}px"
        return f"{round(n * k)}px"
    return re.sub(r"(font-size:\s*)?(\d+)px", one, css)


def _rgba(c: str) -> str:
    q = QColor(c)
    return f"rgba({q.red()}, {q.green()}, {q.blue()}, {q.alpha()})"


def kit_css(mono: str) -> str:
    """The display and its popups as a terminal, in the current theme's palette."""
    fs = f"{FONT_PX}px"
    fg, dim, hi, line, hot = T["fg"], T["dim"], T["hi"], T["line"], T["hot"]
    box, bg, ok = _rgba(T["box"]), T["bg"], T["ok"]
    return f"""
    * {{ font-family: "{mono}", "{FALLBACK_FONT}"; color: {fg}; font-size: {fs}; font-weight: normal; }}
    QToolTip {{ background: {T["panel"]}; color: {hi}; border: 1px solid {line}; font-size: 16px; }}
    QLineEdit {{
        background: {box}; border: 2px solid {line}; border-radius: 4px;
        padding: 0 7px; font-size: {fs}; color: {fg}; selection-background-color: {line};
        selection-color: {hi};
    }}
    QLineEdit:focus {{ border-color: {fg if T["crt"] else hot}; }}
    QLineEdit#url {{ color: {hi}; }}
    QLineEdit[error="true"] {{ border-color: {hot}; }}
    QComboBox QAbstractItemView {{
        background: {bg}; color: {fg}; border: 2px solid {line}; font-size: {fs};
        selection-background-color: {line}; selection-color: {hi}; outline: 0;
    }}
    QLabel#prefix {{ color: {dim}; background: transparent; }}
    #download {{ font-size: {BIG_PX}px; }}
    QLabel#filename {{ color: {hi}; }}
    QLabel#stat {{ color: {dim}; }}
    QPushButton#uninstall {{ background: transparent; border: 0; color: {dim}; font-size: {LINK_PX}px; }}
    QPushButton#uninstall:hover {{ color: {hi}; }}
    QLabel[state="idle"], QLabel#stat[state="idle"] {{ color: {dim}; }}
    QLabel[state="error"], QLabel#stat[state="error"] {{ color: {hot}; }}
    QLabel[state="done"], QLabel#stat[state="done"] {{ color: {ok}; }}
    QDialog {{ background: transparent; border: none; }}
    QDialog QLabel#head {{ color: {hi}; letter-spacing: 4px; }}
    QListWidget {{ background: {box}; border: 2px solid {line}; border-radius: 4px; padding: 4px; }}
    QListWidget::item:selected {{ background: {line}; color: {hi}; }}
    QDialog QPushButton, QFrame#welcome QPushButton {{
        color: {hi}; background: {box}; padding: 2px 14px; min-height: 26px;
        border: 2px solid {line}; border-radius: 4px;
    }}
    QDialog QPushButton:hover, QFrame#welcome QPushButton:hover {{ border-color: {fg if T["crt"] else hi}; }}
    QDialog QPushButton:default, QDialog QPushButton#ok, QFrame#welcome QPushButton {{ border-color: {hot}; }}
    QDialog QPushButton:disabled {{ color: {dim}; border-color: {line}; }}
    QSlider#size {{ min-height: 34px; }}
    QPushButton#apply {{ padding: 2px 16px; }}
    QSlider#size::groove:horizontal {{ height: 4px; background: {line}; border-radius: 2px; }}
    QSlider#size::sub-page:horizontal {{ background: {fg}; border-radius: 2px; }}
    QSlider#size::handle:horizontal {{
        width: 14px; margin: -7px 0; border-radius: 8px; border: 2px solid {hi}; background: {bg};
    }}
    QSlider#size::handle:horizontal:hover {{ border-color: {hot}; }}
    QLabel#sizeValue {{ color: {hi}; }}
    QLabel#hint {{ color: {dim}; font-size: 16px; }}
    QFrame#welcome QLabel {{ background: transparent; }}
    QFrame#welcome QLabel#head {{ color: {hi}; letter-spacing: 4px; }}
    """
