#!/bin/bash
# Double-click to build the standalone macOS app (VeryRareGrabber.app). Needs Python 3.10+ once.
cd "$(dirname "$0")"
echo "Building Very Rare Grabber, this takes a few minutes..."
[ -d .venv-build ] || python3 -m venv .venv-build
.venv-build/bin/python -m pip install --upgrade pip -q
.venv-build/bin/python -m pip install -r requirements-build.txt -q
if .venv-build/bin/python build.py; then
  echo; echo "Done! Your app is dist/VeryRareGrabber.app"
  open dist
else
  echo; echo "Build failed. Scroll up for the error."
fi
read -n 1 -s -r -p "Press any key to close"
