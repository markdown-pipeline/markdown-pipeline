"""MD-193: a scheduled sync that starts before the desktop keychain is unlocked waits for it (bounded) instead of failing.

Root cause: ``SystemKeychain.get`` answers "no key" for a Secret Service that is not up yet, exactly as it does for a reset keychain, and the first
scheduled tick after sign-in asked once. So a few seconds of waiting turned into "restore the keychain entry or remove the vault"."""
import time
from types import SimpleNamespace

import pytest

from mdpipeline import scheduler, usage_hooks, vault
from mdpipeline.config import Pipeline
from mdpipeline.engine import sync_pipeline
from mdpipeline.log import ActivityLog
from mdpipeline.scheduler import run_due

HOUR = 3600


class Clock:
    """A fake clock: sleeping moves it, and a keychain can be told to appear at a given moment."""

    def __init__(self, keychain, appears_at=None):
        self.now, self.keychain, self.appears_at, self.key = 0.0, keychain, appears_at, keychain.key
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        if self.appears_at is not None and self.now >= self.appears_at:
            self.keychain.available = True


@pytest.fixture
def clock(app_data, monkeypatch):
    c = Clock(app_data.keychain)
    monkeypatch.setattr(vault, "_sleep", c.sleep)
    monkeypatch.setattr(vault, "_monotonic", c.monotonic)
    return c


@pytest.fixture
def keychain_vault(app_data):
    """A vault whose key is in the keychain, and the keychain then goes away (the desktop is not unlocked yet)."""
    v = vault.default_vault()
    v.add("github-token", "t", "ghp_secret")
    app_data.keychain.available = False
    return v


def test_waiting_returns_at_once_when_the_vault_opens(app_data, keychain_vault, clock):
    app_data.keychain.available = True
    assert vault.wait_for_keychain() is True
    assert clock.sleeps == []


def test_waiting_ends_as_soon_as_the_keychain_appears(app_data, keychain_vault, clock):
    clock.appears_at = 12
    assert vault.wait_for_keychain(timeout=60, interval=5) is True
    assert clock.now < 60


def test_waiting_gives_up_after_the_limit_when_the_key_never_appears(app_data, keychain_vault, clock):
    assert vault.wait_for_keychain(timeout=60, interval=5) is False
    assert 60 <= clock.now < 70


def test_waiting_does_nothing_when_there_is_no_vault(app_data, clock):
    assert vault.wait_for_keychain() is True
    assert clock.sleeps == []


def test_waiting_does_not_wait_for_a_vault_that_does_not_use_the_keychain(app_data, clock):
    app_data.keychain.available = False
    v = vault.default_vault()
    v.add("github-token", "t", "ghp_secret")          # no keychain: the user-only file (MD-163)
    assert vault.wait_for_keychain() is True and clock.sleeps == []


# --- the scheduler: the first tick of the day, before the keychain is up --------------------------------------------------
@pytest.fixture
def synced(brain, add_pipeline, make_source):
    src = make_source("a", {"1.md": "one"})
    add_pipeline(Pipeline.new("p", [str(src)]))
    sync_pipeline(brain, "p", trigger="cli")


def test_a_due_scheduled_sync_waits_for_the_keychain_before_it_runs(brain, synced, monkeypatch):
    calls = []
    monkeypatch.setattr(scheduler.vault, "wait_for_keychain", lambda *a, **k: calls.append(1) or True)
    (res,) = run_due(brain, now=time.time() + HOUR + 5)
    assert calls == [1] and res.result == "ok"


def test_nothing_waits_when_nothing_is_due(brain, synced, monkeypatch):
    monkeypatch.setattr(scheduler.vault, "wait_for_keychain", lambda *a, **k: (_ for _ in ()).throw(AssertionError("waited")))
    assert run_due(brain, now=time.time() + 60) == []


def test_the_wait_happens_once_per_tick_not_once_per_pipeline(brain, synced, add_pipeline, make_source, monkeypatch):
    add_pipeline(Pipeline.new("q", [str(make_source("b", {"2.md": "two"}))]))
    sync_pipeline(brain, "q", trigger="cli")
    calls = []
    monkeypatch.setattr(scheduler.vault, "wait_for_keychain", lambda *a, **k: calls.append(1) or True)
    assert len(run_due(brain, now=time.time() + HOUR + 5)) == 2 and calls == [1]


# --- telemetry: a scheduled sync that stays locked after the wait is a failure we count ---------------------------------
def _locked(trigger):
    return SimpleNamespace(dry_run=False, result="error", category="vault-locked", plan=None, trigger=trigger, duration_ms=5,
                           counts=lambda: {}, approved=False)


def test_a_scheduled_sync_that_stays_locked_is_reported_as_sync_failed_vault_locked(monkeypatch):
    sent = []
    monkeypatch.setattr(usage_hooks.usage, "emit", lambda name, **p: sent.append((name, p)))
    usage_hooks.sync_finished(_locked("schedule"), Pipeline.new("p", ["/a"]))
    assert [p["error_class"] for n, p in sent if n == "sync_failed"] == ["vault_locked"]


def test_a_manual_locked_run_is_still_only_the_needs_you_signal(monkeypatch):
    sent = []
    monkeypatch.setattr(usage_hooks.usage, "emit", lambda name, **p: sent.append((name, p)))
    usage_hooks.sync_finished(_locked("cli"), Pipeline.new("p", ["/a"]))
    assert [n for n, _ in sent] == ["notice_shown"]


def test_vault_locked_is_a_known_error_class():
    from mdpipeline import usage_events

    assert "vault_locked" in usage_events.ERROR_CLASS.values
