import os
import subprocess
import sys
import time

import pytest

from media_downloader import uninstall


def test_refuses_dangerous_folders(tmp_path):
    assert not uninstall.looks_like_install(os.path.expanduser("~"))
    assert not uninstall.looks_like_install(os.path.abspath(os.sep))
    assert not uninstall.looks_like_install(str(tmp_path))  # random folder
    with pytest.raises(ValueError):
        uninstall.schedule_removal(str(tmp_path))


def test_source_install_root_is_project():
    root = uninstall.install_root()
    assert os.path.isfile(os.path.join(root, "main.py"))
    assert uninstall.looks_like_install(root)


@pytest.mark.skipif(os.name == "nt", reason="posix script path")
def test_removal_waits_for_process_then_deletes(tmp_path):
    fake = tmp_path / "VeryRareGrabber-copy"
    (fake / "media_downloader").mkdir(parents=True)
    (fake / "main.py").write_text("")
    (fake / "media_downloader" / "core.py").write_text("")
    (tmp_path / "keep.mp3").write_text("x")
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    uninstall.schedule_removal(str(fake), pid=sleeper.pid)
    time.sleep(0.5)
    assert fake.exists()            # still running -> not deleted yet
    sleeper.wait()
    for _ in range(50):
        if not fake.exists():
            break
        time.sleep(0.1)
    assert not fake.exists()
    assert (tmp_path / "keep.mp3").exists()


@pytest.mark.skipif(os.name != "nt", reason="windows .bat path")
def test_windows_removal_waits_then_deletes(tmp_path):
    fake = tmp_path / "VeryRareGrabber-copy"
    (fake / "media_downloader").mkdir(parents=True)
    (fake / "main.py").write_text("")
    (fake / "media_downloader" / "core.py").write_text("")
    (tmp_path / "keep.mp3").write_text("x")
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
    uninstall.schedule_removal(str(fake), pid=sleeper.pid)
    time.sleep(2)
    assert fake.exists()            # still running -> not deleted yet
    sleeper.wait()
    for _ in range(150):
        if not fake.exists():
            break
        time.sleep(0.1)
    assert not fake.exists()
    assert (tmp_path / "keep.mp3").exists()
