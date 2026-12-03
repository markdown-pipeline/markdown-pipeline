"""MD-227: a destination or picker folder on a drive with no disk (an empty DVD drive D:) answers within a few seconds instead of hanging.

The drive is faked: the filesystem call for that path blocks (as Windows does on a drive with no media) or fails with "device not ready".
No real hardware is needed."""
import errno
import os
import threading
import time

import pytest

from mdpipeline import drivecheck, firstrun, folderbrowser

EMPTY_DRIVE = "D:\\notes"
RELEASE = threading.Event()


@pytest.fixture(autouse=True)
def fast_timeout_and_release(monkeypatch):
    monkeypatch.setattr(drivecheck, "TIMEOUT_SECONDS", 0.3)
    RELEASE.clear()
    yield
    RELEASE.set()                      # free the blocked threads of the test


def _hang_on_empty_drive(monkeypatch, name):
    real = getattr(os.path, name)

    def fake(path, *a, **k):
        if "D:" in str(path).upper():
            RELEASE.wait(30)           # what a no-media drive does: the call does not come back
            return False
        return real(path, *a, **k)

    monkeypatch.setattr(os.path, name, fake)


def test_ac1_can_create_on_a_drive_with_no_disk_answers_fast_and_says_the_drive_isnt_ready(monkeypatch):
    _hang_on_empty_drive(monkeypatch, "lexists")
    started = time.monotonic()
    reason = firstrun.can_create(EMPTY_DRIVE)
    assert time.monotonic() - started < 3
    assert reason == "The drive D: isn't ready. Connect or insert it, or choose another folder."


def test_ac1_a_device_not_ready_error_is_the_same_answer(monkeypatch):
    def refuse(path):
        raise OSError(errno.ENODEV, "The device is not ready")

    monkeypatch.setattr(os.path, "lexists", refuse)
    reason = firstrun.can_create(EMPTY_DRIVE)
    assert "isn't ready" in reason


def test_ac1_the_destination_check_answers_fast_with_the_reason(monkeypatch):
    _hang_on_empty_drive(monkeypatch, "lexists")
    _hang_on_empty_drive(monkeypatch, "isdir")
    started = time.monotonic()
    res = firstrun.dest_check({"source": "folder", "path": "x", "dest": EMPTY_DRIVE})
    assert time.monotonic() - started < 3
    assert res["ok"] is False and "isn't ready" in res["reason"] and res["exists"] is False


def test_a_normal_folder_is_still_checked_as_before(tmp_path):
    assert firstrun.can_create(str(tmp_path / "new")) == ""


def test_ac2_the_folder_picker_does_not_hang_on_a_drive_with_no_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(folderbrowser, "_home", lambda: str(tmp_path))
    real = os.scandir

    def hang(path="."):
        if "D:" in str(path).upper():
            RELEASE.wait(30)
        return real(path)

    monkeypatch.setattr(os, "scandir", hang)
    monkeypatch.setattr(folderbrowser, "_resolve", lambda p: ("D:\\", None))
    started = time.monotonic()
    out = folderbrowser.list_dir(None, "D:\\")
    assert time.monotonic() - started < 3
    assert out["ok"] is True and out["dirs"] == [] and "isn't ready" in out["note"]["message"]


def test_ac2_listing_the_wsl_drives_does_not_hang_on_one_with_no_disk(monkeypatch, tmp_path):
    (tmp_path / "mnt" / "c").mkdir(parents=True)
    (tmp_path / "mnt" / "d").mkdir()
    version = tmp_path / "version"
    version.write_text("Linux version 5 microsoft-standard")
    monkeypatch.setattr(folderbrowser, "MOUNT_ROOT", str(tmp_path / "mnt"))
    monkeypatch.setattr(folderbrowser, "PROC_VERSION", str(version))
    real = os.path.isdir

    def isdir(path):
        if str(path).endswith("/d"):          # the empty DVD drive
            RELEASE.wait(30)
            return False
        return real(path)

    monkeypatch.setattr(os.path, "isdir", isdir)
    started = time.monotonic()
    assert [os.path.normpath(d) for d in folderbrowser.wsl_drives()] == [str(tmp_path / "mnt" / "c")]   # WSL paths use "/"; normalise for Windows test runs
    assert time.monotonic() - started < 3


def test_ac1_the_first_run_review_of_a_destination_on_an_empty_drive_answers_fast(brain, tmp_path, monkeypatch):
    src = tmp_path / "notes"
    src.mkdir()
    (src / "a.md").write_text("A")
    _hang_on_empty_drive(monkeypatch, "lexists")
    _hang_on_empty_drive(monkeypatch, "exists")
    started = time.monotonic()
    res = firstrun.review(brain, {"source": "folder", "path": str(src), "dest": EMPTY_DRIVE})
    assert time.monotonic() - started < 3
    assert res["ok"] is False and "isn't ready" in res["errors"][0]["message"] and res["errors"][0]["field"] == "destination"
