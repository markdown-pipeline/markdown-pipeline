"""MD-176: after an upgrade, a sync that waits for approval is planned again by the new version, so a plan made by an older version's bug does not keep
asking "Approve". The scheduler does this once per brain per version change, never approves, and never deletes anything by itself."""
import shutil
import time

import pytest

from mdpipeline import scheduler, usage
from mdpipeline.config import Pipeline
from mdpipeline.engine import sync_pipeline
from mdpipeline.log import ActivityLog
from mdpipeline.scheduler import run_due
from mdpipeline.schedulestore import SchedulerStore
from mdpipeline.state import State

HOUR = 3600


@pytest.fixture
def version(monkeypatch):
    """The installed version the scheduler sees; ``version.set("1.1")`` is an upgrade."""
    box = {"v": "1.0"}
    monkeypatch.setattr(scheduler, "installed_version", lambda: box["v"])

    class Setter:
        def set(self, v):
            box["v"] = v

    return Setter()


@pytest.fixture
def blocked(brain, add_pipeline, make_source, version):
    """10 files synced, then 8 vanish at the source: the next scheduled run (version 1.0) is blocked by the guard and waits."""
    src = make_source("a", {f"{i}.md": str(i) for i in range(10)})
    add_pipeline(Pipeline.new("p", [str(src)]))
    sync_pipeline(brain, "p", trigger="cli")
    for f in list(src.glob("*.md"))[:8]:
        f.unlink()
    (res,) = run_due(brain, now=time.time() + HOUR + 5)
    assert res.result == "blocked"
    return src


def runs(brain):
    return [r for r in ActivityLog(brain).read(types={"run"}) if r["pipeline"] == "p" and not r.get("dry_run")]


def raw_files(brain):
    return sorted(p.name for p in (brain.root / "raw/p").rglob("*.md"))


def pending(brain):
    return State.load(brain).pipeline("p").pending_approval


def later():
    return time.time() + 3 * HOUR


def test_after_an_upgrade_a_still_blocking_plan_is_replaced_by_the_new_one(brain, blocked, version):
    old = pending(brain)["change_set_id"]
    (extra,) = [f for f in sorted(blocked.glob("*.md"))][:1]
    extra.unlink()                                                  # the new version sees one more file gone: a different plan
    version.set("1.1")
    (res,) = run_due(brain, now=later())
    assert res.result == "blocked" and pending(brain)["change_set_id"] != old


def test_the_new_plan_is_logged_and_the_pipeline_keeps_waiting(brain, blocked, version):
    before = len(runs(brain))
    version.set("1.1")
    run_due(brain, now=later())
    assert len(runs(brain)) == before + 1 and runs(brain)[-1]["result"] == "blocked"
    assert run_due(brain, now=later() + HOUR) == []                  # still waiting for the person, not retried every tick


def test_after_an_upgrade_a_plan_that_now_fails_leaves_waiting_and_shows_the_new_result(brain, blocked, version):
    shutil.rmtree(blocked)                                          # what the new version sees: the source cannot be read at all
    version.set("1.1")
    (res,) = run_due(brain, now=later())
    assert res.result == "error" and runs(brain)[-1]["result"] == "error"
    assert [r.result for r in run_due(brain, now=later() + 2 * HOUR)] == ["error"]       # treated like any other pipeline again


def test_after_an_upgrade_a_plan_that_needs_no_approval_leaves_waiting(brain, blocked, version):
    for i in range(8, 10):                                          # the source has the files back: the new plan deletes nothing
        (blocked / f"{i}.md").write_text(str(i))
    for i in range(0, 8):
        (blocked / f"{i}.md").write_text(str(i))
    version.set("1.1")
    (res,) = run_due(brain, now=later())
    assert res.result == "ok" and runs(brain)[-1]["result"] == "ok"
    assert raw_files(brain) and len(raw_files(brain)) == 10


def test_the_same_version_leaves_the_waiting_plan_alone(brain, blocked, version):
    before = len(runs(brain))
    assert run_due(brain, now=later()) == []
    assert len(runs(brain)) == before


def test_the_replan_happens_once_per_version_not_on_every_tick(brain, blocked, version):
    version.set("1.1")
    assert len(run_due(brain, now=later())) == 1
    assert run_due(brain, now=later() + HOUR) == []


def test_a_second_upgrade_replans_again(brain, blocked, version):
    version.set("1.1")
    run_due(brain, now=later())
    version.set("1.2")
    assert len(run_due(brain, now=later() + HOUR)) == 1


def test_an_install_with_no_recorded_version_replans_once(brain, blocked, version):
    """The version that introduced this left nothing recorded, so the first tick after the upgrade has no old value to compare."""
    with SchedulerStore().update() as data:
        for entry in data["runtime"].values():
            entry.pop("planned_version", None)
    assert len(run_due(brain, now=later())) == 1


def test_nothing_is_ever_approved_or_deleted_by_the_replan(brain, blocked, version, monkeypatch):
    seen = []
    real = scheduler.sync_pipeline
    monkeypatch.setattr(scheduler, "sync_pipeline", lambda *a, **k: seen.append(k) or real(*a, **k))
    version.set("1.1")
    run_due(brain, now=later())
    assert all(not k.get("approve") and k.get("trigger") == "schedule" for k in seen)
    assert len(raw_files(brain)) == 10


def test_a_pipeline_that_is_not_waiting_is_not_synced_early_by_an_upgrade(brain, add_pipeline, make_source, version):
    add_pipeline(Pipeline.new("p", [str(make_source("a", {"1.md": "one"}))]))
    sync_pipeline(brain, "p", trigger="cli")
    version.set("1.1")
    assert run_due(brain, now=time.time() + 60) == []


def test_the_replan_sends_no_new_usage_event(brain, blocked, version, monkeypatch):
    names = []
    monkeypatch.setattr(usage, "emit", lambda name, **p: names.append(name))
    version.set("1.1")
    run_due(brain, now=later())
    assert not [n for n in names if "replan" in n or "upgrade" in n]
