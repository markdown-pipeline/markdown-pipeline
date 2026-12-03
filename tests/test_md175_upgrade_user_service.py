"""MD-175: after an upgrade on systemd, the user service stays the one process that holds the lock. A restart of a process the user service runs
goes through ``systemctl --user restart`` (systemd stops the old one after its sync and starts the new one as the service), never a detached
``app_start`` process that systemd does not supervise. Anywhere else (no systemd, no unit, a lock held by another process) nothing changes."""
import subprocess
import sys

import pytest

from mdpipeline import autostart, background, scheduler
from mdpipeline.schedulestore import SchedulerStore

SERVICE_PID = 4242


class FakeSystemctl:
    """Replaces ``autostart._run``: records every command and answers like a systemd where the user service is active with ``main_pid``."""

    def __init__(self, main_pid=SERVICE_PID, active=True):
        self.calls: list[tuple[str, ...]] = []
        self.main_pid, self.active = main_pid, active

    def __call__(self, *args):
        self.calls.append(args)
        out = ""
        if "show-environment" in args:
            out = "PATH=/usr/bin\n"
        elif "is-active" in args:
            out = "active\n" if self.active else "inactive\n"
        elif "show" in args and "MainPID" in " ".join(args):
            out = f"{self.main_pid}\n"
        return subprocess.CompletedProcess(list(args), 0 if (self.active or "is-active" not in args) else 3, stdout=out, stderr="")

    def restarts(self):
        return [c for c in self.calls if "restart" in c]


@pytest.fixture
def systemd(monkeypatch, tmp_path):
    """A Linux box with systemd and the user service installed and running as ``SERVICE_PID``."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    fake = FakeSystemctl()
    monkeypatch.setattr(autostart, "_run", fake)
    autostart.enable_user_service()
    fake.calls.clear()
    return fake


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(autostart, "start_now", lambda python=None, how="app_start", wait_for_lock=0: calls.append((how, wait_for_lock)) or True)
    return calls


@pytest.fixture
def running_as(monkeypatch):
    """A background process of an older version that holds the lock as ``pid``."""
    def make(pid):
        monkeypatch.setattr(background, "is_running", lambda: True)
        monkeypatch.setattr(background, "holder_pid", lambda: pid)
        monkeypatch.setattr(background, "running_version", lambda: "0.1.16")
        monkeypatch.setattr(background, "stop", lambda: pytest.fail("systemd stops the old process, the app must not signal it"))
    return make


def announce():
    with SchedulerStore().update() as data:
        data["background"]["announced"] = True


def test_restarting_the_service_process_goes_through_systemctl_and_starts_no_detached_process(systemd, started, running_as):
    announce()
    running_as(SERVICE_PID)
    assert background.restart() == "restarting"
    assert len(systemd.restarts()) == 1 and started == []


def test_the_systemctl_restart_does_not_block_the_command(systemd, started, running_as):
    announce()
    running_as(SERVICE_PID)
    background.restart()
    assert "--no-block" in systemd.restarts()[0]


def test_a_lock_held_by_another_process_is_restarted_the_old_way(systemd, started, running_as, monkeypatch):
    announce()
    running_as(9999)                                           # an app_start / login-item process, not the service's
    stopped = []
    monkeypatch.setattr(background, "stop", lambda: stopped.append(1) or True)
    assert background.restart() == "restarting"
    assert systemd.restarts() == [] and started == [("app_start", background.RESTART_WAIT_SECONDS)] and stopped == [1]


def test_an_inactive_service_is_not_used(systemd, started, running_as, monkeypatch):
    announce()
    systemd.active = False
    running_as(SERVICE_PID)
    monkeypatch.setattr(background, "stop", lambda: True)
    background.restart()
    assert systemd.restarts() == [] and started == [("app_start", background.RESTART_WAIT_SECONDS)]


def test_without_a_unit_file_nothing_calls_systemctl_restart(monkeypatch, started, running_as, tmp_path):
    announce()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "none"))
    fake = FakeSystemctl()
    monkeypatch.setattr(autostart, "_run", fake)
    running_as(SERVICE_PID)
    monkeypatch.setattr(background, "stop", lambda: True)
    background.restart()
    assert fake.restarts() == [] and started == [("app_start", background.RESTART_WAIT_SECONDS)]


def test_off_is_still_off(systemd, started):
    scheduler.set_background(False)
    assert background.restart() == "off" and systemd.restarts() == [] and started == []


def test_an_older_process_that_ends_at_once_is_reported_as_unsafe_through_systemd_too(systemd, started, running_as, monkeypatch):
    announce()
    running_as(SERVICE_PID)
    monkeypatch.setattr(background, "running_version", lambda: "0.1.15")
    assert background.restart() == "restarting-unsafe" and len(systemd.restarts()) == 1


def test_the_unit_waits_for_a_sync_to_finish_before_systemd_stops_it(systemd, tmp_path):
    """systemd kills a service after ``TimeoutStopSec`` (90 s by default); a sync in progress may take longer, so the unit asks for the restart window."""
    text = autostart.service_path().read_text(encoding="utf-8")
    assert f"TimeoutStopSec={background.RESTART_WAIT_SECONDS}" in text


def test_an_existing_older_unit_is_rewritten_before_the_restart(systemd, started, running_as):
    announce()
    path = autostart.service_path()
    path.write_text(path.read_text(encoding="utf-8").replace(f"TimeoutStopSec={background.RESTART_WAIT_SECONDS}\n", ""), encoding="utf-8")
    running_as(SERVICE_PID)
    background.restart()
    assert f"TimeoutStopSec={background.RESTART_WAIT_SECONDS}" in path.read_text(encoding="utf-8")
    assert any("daemon-reload" in c for c in systemd.calls)
