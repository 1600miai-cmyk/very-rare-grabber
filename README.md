# Very Rare Grabber

## ⬇ Download

[![Download for Windows](https://img.shields.io/badge/Download-Windows-1fb7b0?style=for-the-badge&logo=windows)](https://github.com/1600miai-cmyk/very-rare-grabber/releases/latest/download/VeryRareGrabber-Setup.exe)
[![Download for macOS](https://img.shields.io/badge/Download-macOS-1fb7b0?style=for-the-badge&logo=apple)](https://github.com/1600miai-cmyk/very-rare-grabber/releases/latest/download/VeryRareGrabber-macos.dmg)
[![Download for Linux](https://img.shields.io/badge/Download-Linux-1fb7b0?style=for-the-badge&logo=linux)](https://github.com/1600miai-cmyk/very-rare-grabber/releases/latest/download/VeryRareGrabber-linux.zip)

- **Windows:** run `VeryRareGrabber-Setup.exe`, click Install. It adds a Start menu entry (and a desktop
  shortcut if you tick it). No admin rights needed. If Windows SmartScreen shows a blue box, click
  **More info → Run anyway** (the app isn't code-signed).
- **macOS:** open the `.dmg`, drag the app onto **Applications**. The first time, right-click the app →
  **Open** (or System Settings → Privacy & Security → **Open Anyway**).
- **Linux:** unzip and run `VeryRareGrabber/VeryRareGrabber`.

Later, the **Update** button in the app gets new versions by itself.

A small desktop app: paste a YouTube, X/Twitter or Instagram link (reels and videos), pick a format and quality, and click **Download**.

![screenshot](screenshot.png)

It wears the Very Rare design: a glossy turquoise round head with a blue CRT display
(light scanlines and glow) that holds every control, set in the Departure Mono bitmap font (OFL, bundled). There's no window frame or background, just the head on your desktop.

- On launch nothing shows until everything is loaded; then the head pops in with a little bounce and its screen
  switches on like an old CRT. Closing it puffs up, bounces and shrinks away. While a download runs the screen says "miku is eating, wait a little" (with a little disc sound when it starts), then "COMPLETED !".
- Drag it by the hair or the lower rim. The two top buttons minimize and close (closing during a download asks first).
- The left side buttons open **info** (top: version with a link to this page, download count and total size)
  and **settings** (bottom: app size from 100% down to 70% with APPLY, and the theme: Default, TETO or OLED).
- Paste, pick format and quality, press **Download** or Enter. Mistyped links show a pink message right in the
  display. While downloading you see the title, %, MB done / total and speed; the bar sweeps when the size is unknown.
- While a download runs, its thumbnail shows dimmed inside the display behind the controls (a frame of the video
  if the link has no thumbnail). Before and after, the display is black.
- Secret: type SATURN in the link field. The screen switches off, plays a video with sound, and switches back on when it ends (or with the little × top-left, or Esc).
- GIFs use 15 fps and the first 10 seconds (the design has no slot for GIF timing; `--wig` and older skins still have it).

The kit's artwork lives in `media_downloader/kit/` (rebuild it with `python tools/make_kit_assets.py <kit folder>`).

Size: the head shows at 65% size (tamagotchi-style); `python main.py --big` shows it full size.

Other looks: `python main.py --wig` (3D chrome twin tails), `--cartoon` (flat cartoon), `--y2k` (3D teal chrome), `--aero` (Frutiger Aero glass), `--chrome` (liquid-chrome head), `--kitty` (the silver cat-eared skin) or `--classic` (a normal window).

| Format | Options |
|---|---|
| **MP4** video | Best, 4K, 1440p, 1080p, 720p, 480p, 360p (H.264 preferred up to 1080p so it plays everywhere) |
| **WebM** video | same resolutions |
| **MP3** audio | 320 / 256 / 192 / 128 kbps |
| **M4A** audio | 320 / 256 / 192 / 128 kbps |
| **WAV** audio | lossless |
| **GIF** | width 320–800 px, 10–25 fps, start time and length (great for X "GIFs", which are really MP4s) |

Other features: paste several links separated by spaces and they download one after another, progress and speed, cancel,
"sign-in cookies from your browser" for age-restricted or login-only posts, title/artist metadata, and it remembers
your folder and format. Double-click a finished row to show the file.

Under the hood it uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) for downloading and ffmpeg for merging and
converting, so it also works with many other sites yt-dlp supports.

## Run it (Windows, macOS, Linux)

You need **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/); on Windows tick
"Add python.exe to PATH" during install). Nothing else: ffmpeg and the Deno JS runtime that YouTube now needs
come in through pip.

- **Windows:** double-click `run.bat`
- **macOS:** double-click `run.command` (first time: right-click → Open, because it's downloaded). Or run `./run.sh` in Terminal.
- **Linux:** `./run.sh`

The first launch sets up a private `.venv` folder (about a minute). Later launches also update yt-dlp, because
YouTube and X change often and an old yt-dlp is the #1 reason downloads stop working.

Manual alternative:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Build a standalone app (no Python needed to run it)

Easiest: **Windows** double-click `build-windows.bat`, **macOS** double-click `build-mac.command`. It installs
what it needs (first time only), builds, and opens the folder with the app. Python 3.10+ is the only requirement.

By hand, on the OS you're building for:

```bash
pip install -r requirements-build.txt
python build.py
```

You get `dist/VeryRareGrabber/` (or `VeryRareGrabber.app` on macOS) plus a zip. ffmpeg and Deno are bundled
inside. To build for all three systems at once, push this folder to a GitHub repo and run the
**Build desktop apps** workflow (Actions tab), or push a tag like `v1.0.0` to attach the zips to a release.

The builds aren't code-signed, so Windows SmartScreen will say "unknown publisher" (More info → Run anyway) and
macOS needs right-click → Open the first time.

## Updates

The **Update** button (under Open folder) asks GitHub for the newest release of the repo set in
`media_downloader/updater.py` (`REPO = "owner/name"`). If there is a newer version it asks you,
downloads it, swaps it in and restarts the app. Your downloads and settings are kept.

- Built app (.exe / .app): it downloads `VeryRareGrabber-windows|macos|linux.zip` from the release.
- Running from source: it downloads the source of the release and copies it over (your `.venv` stays).

The repo must be **public** (the app checks without logging in).

**Publishing a new version:** change the number in `media_downloader/__init__.py` (e.g. `"2.0.1"`) and push
to `main`. GitHub Actions tests and builds Windows, macOS and Linux, then creates the release `v2.0.1` with the
three zips; every installed app then sees it on **Update**.

## Troubleshooting

- **"Sign in to confirm you're not a bot" / age-restricted / private X post:** set *Sign-in cookies from* to the
  browser where you're logged in (close that browser first if it's Chrome on Windows).
- **A download that used to work now fails:** update yt-dlp (`run.bat`/`run.sh` do this automatically; for a
  built app, rebuild it).
- **Only low-quality YouTube formats show up:** the Deno runtime is missing; the footer of the window says whether
  it was found. `pip install deno` fixes it.
- Hover the status line to see the full error for anything that fails (`--kitty` and `--classic` also show a full log).

## Tests

```bash
pip install -r requirements-build.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

The tests run fully offline: they serve a generated clip from a local web server and push it through every
output format.

## Credits

Pixel fonts: [VT323](https://fonts.google.com/specimen/VT323) and
[Silkscreen](https://fonts.google.com/specimen/Silkscreen), both under the SIL Open Font License
(see `media_downloader/fonts/`). All skin art is original and drawn in code in `media_downloader/skin.py` and `skin_idol.py`.

## Fair use

This is for downloading content you have the right to save, such as your own uploads, Creative Commons or
public-domain material, or media the owner lets you download. YouTube's Terms of Service do not allow downloading
except where YouTube provides a download button or link, and X's and Instagram's terms restrict scraping and redistribution. You
are responsible for how you use it. Don't use it to redistribute copyrighted content.
