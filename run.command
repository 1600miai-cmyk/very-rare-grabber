#!/usr/bin/env bash
# macOS / Linux launcher: creates a local virtualenv on first run, keeps yt-dlp fresh, starts the app.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [ ! -d .venv ]; then
  echo "First run: setting up (takes a minute)…"
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install -r requirements.txt -q
else
  # Sites change often; keep the download engine current (fast when already up to date)
  .venv/bin/python -m pip install -U "yt-dlp[default]" -q || true
fi
exec .venv/bin/python main.py
