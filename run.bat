@echo off
rem Windows launcher: creates a local virtualenv on first run, keeps yt-dlp fresh, starts the app.
cd /d "%~dp0"
if not exist .venv (
  echo First run: setting up, this takes a minute...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip -q
  .venv\Scripts\python -m pip install -r requirements.txt -q
) else (
  .venv\Scripts\python -m pip install -U "yt-dlp[default]" -q
)
start "" .venv\Scripts\pythonw main.py
