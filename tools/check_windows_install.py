"""End-to-end check of the Windows Setup on a real Windows machine (run by the workflow).

    python tools/check_windows_install.py dist/VeryRareGrabber-Setup.exe

1. install silently                      -> app + uninstaller in place
2. reinstall while the app is open       -> must not stop on "file is already open";
                                            shortcuts under the old name get the new one
3. the in-app Update path (new Setup run silently after the app quits) -> app restarts
4. the in-app Uninstall path             -> folder removed
5. install again right after uninstalling
6. uninstall with the app open           -> folder removed
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from media_downloader import uninstall, updater  # noqa: E402

SETUP = os.path.abspath(sys.argv[1])
ROOT = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "VeryRareGrabber")
EXE = os.path.join(ROOT, "VeryRareGrabber.exe")
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0B7C1A-3F5D-4B8E-9C2A-7D1F0E4A5B66}_is1"
SHORTCUTS = [os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs"),
             os.path.join(os.environ["USERPROFILE"], "Desktop")]
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"]


def step(msg):
    print(f"\n=== {msg}", flush=True)


def pids():
    out = subprocess.run(["tasklist", "/NH", "/FI", "IMAGENAME eq VeryRareGrabber.exe", "/FO", "CSV"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"VeryRareGrabber')}


def wait(cond, secs, what):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return
        time.sleep(1)
    raise SystemExit(f"FAILED: {what}")


def install():
    r = subprocess.run([SETUP, *SILENT], timeout=600)
    assert r.returncode == 0, f"Setup exit code {r.returncode}"
    assert os.path.isfile(EXE) and os.path.isfile(os.path.join(ROOT, "unins000.exe")), "files missing"


def shortcut(folder, name):
    return os.path.join(folder, name + ".lnk")


def check_names():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        shown = winreg.QueryValueEx(key, "DisplayName")[0]
    assert shown == "Rare Grabber", f"Windows shows {shown!r}"
    for folder in SHORTCUTS:
        assert os.path.isfile(shortcut(folder, "Rare Grabber")), f"no shortcut in {folder}"
        assert not os.path.exists(shortcut(folder, "Very Rare Grabber")), f"old shortcut left in {folder}"


def start_app():
    before = pids()
    subprocess.Popen([EXE], cwd=ROOT)
    wait(lambda: pids() - before, 60, "app did not start")
    time.sleep(6)                                   # let it finish loading
    return (pids() - before).pop()


def quit_app(pid):
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)


step("1. install")
install()
check_names()

step("2. reinstall while the app is open")
pid = start_app()
for place in SHORTCUTS:
    os.replace(shortcut(place, "Rare Grabber"), shortcut(place, "Very Rare Grabber"))
install()
wait(lambda: pid not in pids(), 30, "old app still running after reinstall")
check_names()

step("3. update: new Setup runs after the app quits, then the app restarts")
pid = start_app()
copy = os.path.join(tempfile.mkdtemp(), "VeryRareGrabber-Setup.exe")
shutil.copy2(SETUP, copy)
updater._schedule_setup(ROOT, copy, pid)
time.sleep(2)
quit_app(pid)
wait(lambda: any(p != pid for p in pids()), 300, "app did not restart after the update")
assert updater.setup_installed(ROOT), "uninstaller lost after update"
new_pid = next(p for p in pids() if p != pid)

step("4. in-app uninstall")
assert uninstall.looks_like_install(ROOT) or os.path.isfile(EXE)
uninstall.schedule_removal(ROOT, pid=new_pid, verify=False)   # (this script isn't the frozen app)
time.sleep(2)
quit_app(new_pid)
wait(lambda: not os.path.exists(EXE), 180, "app files still there after uninstall")

step("5. install again right after uninstalling")
time.sleep(3)
install()

step("6. uninstall from Windows while the app is open")
pid = start_app()
r = subprocess.run([os.path.join(ROOT, "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
assert r.returncode == 0, f"uninstaller exit code {r.returncode}"
wait(lambda: not os.path.exists(EXE), 180, "app files still there after Windows uninstall")
wait(lambda: pid not in pids(), 30, "app still running after uninstall")

print("\nALL WINDOWS INSTALL CHECKS PASSED", flush=True)
