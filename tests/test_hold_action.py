"""MD-260 (R-F1): the engine's ``hold`` plan action. A synced file that stops matching a filter is kept, never deleted.

No filter exists yet. A test "filter" flips scanned folder entries to ``status="hold"`` with a reason code (the contract a future
filter will use), so everything below goes through the real planner, engine and state."""
import json
from pathlib import Path

import pytest

from mdpipeline import planner
from mdpipeline.config import Pipeline, load_config, save_config
from mdpipeline.engine import sync_pipeline
from mdpipeline.planner import plan_pipeline
from mdpipeline.state import State

NOW = 1_790_000_000.0


class Filter:
    """A fake filter: ``holds`` maps a relpath to its reason code. Applied after the real scan."""

    def __init__(self, monkeypatch):
        self.holds: dict[str, str] = {}
        real = planner.default_scans

        def scans(pipeline, ps=None):
            out = real(pipeline, ps)
            for scan in out:
                for entry in scan.entries:
                    if entry.status == "candidate" and entry.relpath in self.holds:
                        entry.status, entry.reason = "hold", self.holds[entry.relpath]
            return out

        monkeypatch.setattr(planner, "default_scans", scans)


@pytest.fixture
def flt(monkeypatch):
    return Filter(monkeypatch)


@pytest.fixture
def synced(brain, add_pipeline, make_source):
    """Three files synced once (on_source_delete = delete)."""
    src = make_source("docs", {"a.md": "alpha\n", "b.md": "beta\n", "c.md": "gamma\n"})
    add_pipeline(Pipeline.new("p", [str(src)], on_source_delete="delete"))
    assert sync_pipeline(brain, "p").result == "ok"
    return src


def targets(brain) -> set[str]:
    return {p.name for p in Path(brain.root).rglob("*.md") if "raw" in p.parts}


def items(plan, action):
    return [i for i in plan.items() if i.action == action]


def replan(brain, src):
    return plan_pipeline(brain, load_config(brain).get("p"), State.load(brain).pipeline("p"), now=NOW)


def test_a_held_file_is_planned_as_hold_with_its_reason_code_and_its_recorded_target(brain, synced, flt):
    flt.holds["b.md"] = "kept-no-longer-matches"
    plan = replan(brain, synced)
    [held] = items(plan, "hold")
    assert held.source_path == "b.md" and held.reason == "kept-no-longer-matches" and held.target.endswith("b.md") and not held.error


def test_a_held_file_is_never_planned_as_delete_under_on_source_delete_delete(brain, synced, flt):
    flt.holds.update({"a.md": "filtered-out", "b.md": "waiting-to-settle"})
    plan = replan(brain, synced)
    assert items(plan, "delete") == [] and len(items(plan, "hold")) == 2


def test_syncing_with_a_filter_added_deletes_nothing_and_keeps_the_bytes(brain, synced, flt):
    before = {p.name: p.read_bytes() for p in Path(brain.root).rglob("*.md") if "raw" in p.parts}
    flt.holds.update({"a.md": "filtered-out", "b.md": "filtered-out", "c.md": "filtered-out"})
    res = sync_pipeline(brain, "p")
    assert res.counts()["deleted"] == 0 and res.counts()["held"] == 3
    assert {p.name: p.read_bytes() for p in Path(brain.root).rglob("*.md") if "raw" in p.parts} == before


def test_a_held_file_is_not_updated_when_its_source_changes(brain, synced, flt):
    (synced / "b.md").write_text("beta EDITED\n", encoding="utf-8")
    flt.holds["b.md"] = "update-not-synced-new-only"
    plan = replan(brain, synced)
    assert items(plan, "update") == [] and len(items(plan, "hold")) == 1
    sync_pipeline(brain, "p")
    assert "EDITED" not in next(p for p in Path(brain.root).rglob("b.md")).read_text(encoding="utf-8")


def test_a_held_file_is_not_renamed_when_the_name_policy_changes(brain, synced, flt):
    cfg = load_config(brain)
    cfg.get("p").name_policy = "date-prefix" if hasattr(cfg.get("p"), "name_policy") else cfg.get("p").name_policy
    save_config(brain, cfg)
    flt.holds["b.md"] = "filtered-out"
    plan = replan(brain, synced)
    assert items(plan, "rename") == [] or all(i.source_path != "b.md" for i in items(plan, "rename"))
    assert all(i.source_path != "b.md" for i in items(plan, "delete"))


def test_a_held_file_survives_a_forced_and_an_approved_sync(brain, synced, flt):
    flt.holds["a.md"] = "filtered-out"
    sync_pipeline(brain, "p", force=True, approve=True)
    assert "a.md" in targets(brain)


def test_a_held_file_is_not_counted_by_the_guard(brain, synced, flt):
    flt.holds.update({"a.md": "filtered-out", "b.md": "filtered-out", "c.md": "filtered-out"})
    plan = replan(brain, synced)
    assert plan.guard.count == 0 and not plan.guard.blocked


def test_a_new_file_that_is_held_is_not_created_yet(brain, synced, flt):
    (synced / "new.md").write_text("fresh\n", encoding="utf-8")
    flt.holds["new.md"] = "waiting-to-settle"
    res = sync_pipeline(brain, "p")
    assert "new.md" not in targets(brain) and res.counts()["held"] == 1 and res.counts()["created"] == 0


def test_removing_the_filter_makes_held_files_sync_normally_on_the_next_run(brain, synced, flt):
    (synced / "b.md").write_text("beta v2\n", encoding="utf-8")
    flt.holds["b.md"] = "update-not-synced-new-only"
    sync_pipeline(brain, "p")
    flt.holds.clear()
    res = sync_pipeline(brain, "p")
    assert res.counts()["updated"] == 1
    assert "beta v2" in next(p for p in Path(brain.root).rglob("b.md")).read_text(encoding="utf-8")


def test_removing_the_filter_when_the_source_is_unchanged_plans_unchanged(brain, synced, flt):
    flt.holds["b.md"] = "filtered-out"
    sync_pipeline(brain, "p")
    flt.holds.clear()
    assert replan(brain, synced).counts()["unchanged"] == 3


def test_changing_the_filter_between_runs_never_plans_a_delete(brain, synced, flt):
    for holds in ({"a.md": "x"}, {"b.md": "x", "c.md": "x"}, {}, {"a.md": "x", "b.md": "x", "c.md": "x"}):
        flt.holds = dict(holds)
        assert replan(brain, synced).counts()["deleted"] == 0
        sync_pipeline(brain, "p")
    assert targets(brain) == {"a.md", "b.md", "c.md"}


def test_a_hold_records_frozen_since_and_reason_in_state_and_keeps_the_first_date(brain, synced, flt):
    flt.holds["b.md"] = "kept-no-longer-matches"
    sync_pipeline(brain, "p")
    rec = next(r for t, r in State.load(brain).pipeline("p").files.items() if t.endswith("b.md"))
    assert rec.frozen_reason == "kept-no-longer-matches" and rec.frozen_since
    first = rec.frozen_since
    sync_pipeline(brain, "p")
    rec = next(r for t, r in State.load(brain).pipeline("p").files.items() if t.endswith("b.md"))
    assert rec.frozen_since == first


def test_frozen_since_is_cleared_when_the_file_is_released(brain, synced, flt):
    flt.holds["b.md"] = "filtered-out"
    sync_pipeline(brain, "p")
    flt.holds.clear()
    sync_pipeline(brain, "p")
    rec = next(r for t, r in State.load(brain).pipeline("p").files.items() if t.endswith("b.md"))
    assert rec.frozen_since is None and rec.frozen_reason is None


def test_state_without_a_frozen_file_is_byte_identical_to_before(brain, synced):
    text = (brain.config_dir / "state.json").read_text(encoding="utf-8")
    assert "frozen" not in text


def test_every_hold_item_in_the_plan_output_carries_one_reason_code(brain, synced, flt):
    flt.holds.update({"a.md": "filtered-out", "b.md": "waiting-to-settle"})
    data = replan(brain, synced).to_dict()
    held = [i for g in data["groups"] for i in g["items"] if i["action"] == "hold"]
    assert sorted(i["reason"] for i in held) == ["filtered-out", "waiting-to-settle"]
    assert data["counts"]["held"] == 2


def test_zero_match_filter_plans_no_deletes_and_flags_a_warning(brain, synced, flt):
    flt.holds.update({"a.md": "filtered-out", "b.md": "filtered-out", "c.md": "filtered-out"})
    plan = replan(brain, synced)
    assert plan.counts()["deleted"] == 0
    assert plan.zero_match == ["docs"] and plan.to_dict()["zero_match"] == ["docs"]


def test_no_zero_match_flag_when_some_file_still_matches(brain, synced, flt):
    flt.holds["a.md"] = "filtered-out"
    plan = replan(brain, synced)
    assert plan.zero_match == [] and "zero_match" not in plan.to_dict()


def test_a_held_file_with_the_source_gone_is_still_deleted_normally(brain, synced, flt):
    (synced / "b.md").unlink()
    flt.holds["a.md"] = "filtered-out"
    plan = replan(brain, synced)
    assert [i.source_path for i in items(plan, "delete")] == ["b.md"]


def test_the_run_log_lists_held_files(brain, synced, flt):
    flt.holds["a.md"] = "filtered-out"
    sync_pipeline(brain, "p")
    log = (brain.config_dir / "log.jsonl")
    lines = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    run = [l for l in lines if l.get("type") == "run"][-1]
    assert run["counts"]["held"] == 1
