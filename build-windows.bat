@echo off
rem Double-click to build the standalone Windows app (VeryRareGrabber.exe). Needs Python 3.10+ once.
cd /d "%~dp0"
echo Building Very Rare Grabber, this takes a few minutes...
if not exist .venv-build (
  py -3 -m venv .venv-build 2>nul || python -m venv .venv-build
)
.venv-build\Scripts\python -m pip install --upgrade pip -q
.venv-build\Scripts\python -m pip install -r requirements-build.txt -q
.venv-build\Scripts\python build.py
if errorlevel 1 (
  echo.
  echo Build failed. Scroll up for the error.
  pause
  exit /b 1
)
echo.
echo Done! Your app is in dist\VeryRareGrabber\VeryRareGrabber.exe
explorer dist\VeryRareGrabber
pause
