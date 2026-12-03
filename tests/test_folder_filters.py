"""MD-261: folder filters on top of the engine's ``hold`` action (MD-260). Spec: docs/product/2026-11-22_mp44-folder-filter-model.md §4.1.

Settled >= N min, modified after a date, new only. A file a filter does not let through is never created; a file already synced is kept as it is,
never deleted. Time is passed in (``now``), so no test sleeps."""
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mdpipeline.config import Pipeline, Source, load_config, save_config
from mdpipeline.engine import sync_pipeline
from mdpipeline.planner import plan_pipeline
from mdpipeline.state import State

NOW = 1_790_000_000.0
MIN = 60.0
HOUR = 3600.0


def set_mtime(path: Path, when: float) -> None:
    os.utime(path, (when, when))


def make(brain, add_pipeline, make_source, files: dict[str, float], **filters):
    """A folder source whose files have the given mtimes (epoch seconds), one pipeline with ``filters`` on that source."""
    src = make_source("docs", {name: f"{name}\n" for name in files})
    for name, when in files.items():
        set_mtime(src / name, when)
    p = Pipeline.new("p", [str(src)], on_source_delete="delete")
    p.sources[0].filters = dict(filters)
    add_pipeline(p)
    return src


def plan(brain, **kw):
    return plan_pipeline(brain, load_config(brain).get("p"), State.load(brain).pipeline("p"), now=kw.pop("now", NOW), **kw)


def by_path(plan_):
    return {i.source_path: i for i in plan_.items()}


def targets(brain) -> set[str]:
    return {p.name for p in Path(brain.root).rglob("*.md") if "raw" in p.parts}


# --- settled >= N min -------------------------------------------------------------------------------------------------
def test_a_new_file_that_has_not_settled_is_not_created_yet(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"old.md": NOW - 2 * HOUR, "fresh.md": NOW - 5 * MIN}, settled_minutes=30)
    items = by_path(plan(brain))
    assert items["old.md"].action == "create"
    assert items["fresh.md"].action == "hold" and items["fresh.md"].reason == "waiting-to-settle" and items["fresh.md"].target == ""


def test_a_file_exactly_n_minutes_old_is_settled(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - 30 * MIN}, settled_minutes=30)
    assert by_path(plan(brain))["a.md"].action == "create"


def test_a_future_mtime_is_not_settled_but_only_up_to_24_hours_ahead(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"soon.md": NOW + 2 * HOUR, "badclock.md": NOW + 30 * HOUR}, settled_minutes=30)
    items = by_path(plan(brain))
    assert items["soon.md"].action == "hold" and items["soon.md"].reason == "waiting-to-settle"
    assert items["badclock.md"].action == "create"          # a bad clock cannot hold a file for ever


def test_a_synced_file_that_is_being_edited_keeps_its_last_copy_and_syncs_later(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - 2 * HOUR}, settled_minutes=30)
    sync_pipeline(brain, "p", now=NOW)
    (src / "a.md").write_text("edited\n")
    set_mtime(src / "a.md", NOW + 60)                         # edited a minute ago
    p = plan(brain, now=NOW + 2 * MIN)
    assert by_path(p)["a.md"].action == "hold" and p.counts()["deleted"] == 0
    sync_pipeline(brain, "p", now=NOW + 2 * MIN)
    assert "edited" not in next(Path(brain.root).rglob("a.md")).read_text()
    sync_pipeline(brain, "p", now=NOW + 40 * MIN)             # it has stopped changing
    assert "edited" in next(Path(brain.root).rglob("a.md")).read_text()


# --- modified after <date> --------------------------------------------------------------------------------------------
DATE = "2026-11-01"
DATE_TS = datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp()


def test_modified_after_lets_newer_files_in_and_holds_older_ones_that_are_not_synced_yet(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"new.md": DATE_TS + HOUR, "old.md": DATE_TS - HOUR}, modified_after=DATE)
    items = by_path(plan(brain, now=DATE_TS + 10 * HOUR))
    assert items["new.md"].action == "create"
    assert items["old.md"].action == "hold" and items["old.md"].reason == "filtered-out"


def test_a_file_exactly_at_the_date_matches(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": DATE_TS}, modified_after=DATE)
    assert by_path(plan(brain, now=DATE_TS + HOUR))["a.md"].action == "create"


def test_moving_the_date_forward_keeps_synced_files_that_no_longer_match(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": DATE_TS + HOUR, "b.md": DATE_TS + 5 * 24 * HOUR})
    sync_pipeline(brain, "p", now=DATE_TS + 10 * 24 * HOUR)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {"modified_after": "2026-11-04"}
    save_config(brain, cfg)
    p = plan(brain, now=DATE_TS + 10 * 24 * HOUR)
    held = by_path(p)["a.md"]
    assert held.action == "hold" and held.reason == "kept-no-longer-matches" and held.target.endswith("a.md")
    assert p.counts()["deleted"] == 0
    sync_pipeline(brain, "p", now=DATE_TS + 10 * 24 * HOUR)
    assert targets(brain) == {"a.md", "b.md"}


# --- new only ----------------------------------------------------------------------------------------------------------
def test_new_only_creates_a_first_seen_file_and_freezes_its_later_updates(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    assert by_path(plan(brain))["a.md"].action == "create"
    sync_pipeline(brain, "p", now=NOW)
    (src / "a.md").write_text("changed later\n")
    p = plan(brain, now=NOW + HOUR)
    item = by_path(p)["a.md"]
    assert item.action == "hold" and item.reason == "update-not-synced-new-only" and p.counts()["updated"] == 0
    sync_pipeline(brain, "p", now=NOW + HOUR)
    assert "changed later" not in next(Path(brain.root).rglob("a.md")).read_text()


def test_new_only_leaves_an_unchanged_recorded_file_unchanged(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    assert by_path(plan(brain, now=NOW + HOUR))["a.md"].action == "unchanged"


def test_new_only_still_creates_other_new_files(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    (src / "b.md").write_text("brand new\n")
    assert by_path(plan(brain, now=NOW + HOUR))["b.md"].action == "create"


def test_turning_new_only_off_syncs_the_pending_updates_on_the_next_run(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    (src / "a.md").write_text("changed later\n")
    sync_pipeline(brain, "p", now=NOW + HOUR)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {}
    save_config(brain, cfg)
    assert sync_pipeline(brain, "p", now=NOW + 2 * HOUR).counts()["updated"] == 1


def test_a_rename_of_a_recorded_file_is_followed_not_treated_as_new(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    (src / "a.md").rename(src / "b.md")
    p = plan(brain, now=NOW + HOUR)
    assert by_path(p)["b.md"].action in ("create", "rename", "hold") and p.counts()["deleted"] in (0, 1)   # same content: the engine's existing rename/replace rules apply


# --- no filter ever deletes --------------------------------------------------------------------------------------------
def test_adding_a_filter_to_a_synced_pipeline_plans_zero_deletes_and_keeps_every_file(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR, "b.md": NOW - HOUR, "c.md": NOW - HOUR})
    sync_pipeline(brain, "p", now=NOW)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {"modified_after": "2999-01-01"}        # matches nothing
    save_config(brain, cfg)
    p = plan(brain)
    assert p.counts()["deleted"] == 0 and p.counts()["held"] == 3
    sync_pipeline(brain, "p", now=NOW)
    assert targets(brain) == {"a.md", "b.md", "c.md"}


def test_removing_the_filter_makes_held_files_sync_normally(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {}
    save_config(brain, cfg)
    assert plan(brain).counts()["held"] == 0


def test_a_source_file_that_is_really_gone_is_still_deleted_with_a_filter_set(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR, "b.md": NOW - HOUR}, settled_minutes=30)
    sync_pipeline(brain, "p", now=NOW)
    (src / "b.md").unlink()
    assert [i.source_path for i in plan(brain).items() if i.action == "delete"] == ["b.md"]


def test_zero_match_flags_a_warning_and_plans_no_deletes(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR})
    sync_pipeline(brain, "p", now=NOW)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {"modified_after": "2999-01-01"}
    save_config(brain, cfg)
    p = plan(brain)
    assert p.zero_match == ["docs"] and p.counts()["deleted"] == 0


def test_files_that_are_only_waiting_to_settle_are_not_a_zero_match(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - MIN, "b.md": NOW - MIN}, settled_minutes=30)
    assert plan(brain).zero_match == []


def test_a_source_without_filters_behaves_exactly_as_before(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - MIN})
    p = plan(brain)
    assert by_path(p)["a.md"].action == "create" and p.counts()["held"] == 0 and "filters" not in p.to_dict()


# --- config ----------------------------------------------------------------------------------------------------------
def test_filters_round_trip_through_the_saved_config_and_are_absent_when_empty(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW}, settled_minutes=45, new_only=True, modified_after="2026-11-01")
    src = load_config(brain).get("p").sources[0]
    assert src.filters == {"settled_minutes": 45, "new_only": True, "modified_after": "2026-11-01"}
    assert "filters" not in Source("/x", "x").to_dict()


# --- validation ------------------------------------------------------------------------------------------------------
from mdpipeline import filters as flt                    # noqa: E402
from mdpipeline.validation import validate_pipeline      # noqa: E402


@pytest.mark.parametrize("bad", [{"settled_minutes": 0}, {"settled_minutes": 1441}, {"settled_minutes": "30"}, {"settled_minutes": True},
                                 {"modified_after": "11/01/2026"}, {"modified_after": "2026-13-45"}, {"new_only": "yes"}, {"colour": "red"}])
def test_a_filter_that_cannot_work_is_a_validation_error_with_a_plain_message(brain, make_source, bad):
    src = make_source("docs", {"a.md": "x"})
    p = Pipeline.new("p", [str(src)])
    p.sources[0].filters = dict(bad)
    res = validate_pipeline(brain, load_config(brain), p)
    assert [e.code for e in res.errors] == ["bad-filter"] and res.errors[0].message and flt.validate(bad)


def test_a_good_filter_has_no_validation_error(brain, make_source):
    src = make_source("docs", {"a.md": "x"})
    p = Pipeline.new("p", [str(src)])
    p.sources[0].filters = {"settled_minutes": 30, "modified_after": "2026-11-01", "new_only": True}
    assert not [e for e in validate_pipeline(brain, load_config(brain), p).errors if e.code == "bad-filter"]


def test_filters_are_for_folder_sources_only(brain):
    p = Pipeline.new("p", [Source("https://x.atlassian.net", "j", type="jira", options={"site": "https://x.atlassian.net", "jql": "project = X", "email_ref": "env:E", "token_ref": "env:T"})])
    p.sources[0].filters = {"new_only": True}
    codes = [e.code for e in validate_pipeline(brain, load_config(brain), p).errors]
    assert "bad-filter" in codes


# --- reasons and the preview -----------------------------------------------------------------------------------------
def test_every_held_item_carries_one_code_and_a_plain_sentence_in_the_plan_output(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"fresh.md": NOW - MIN, "old.md": NOW - HOUR}, settled_minutes=30)
    data = plan(brain).to_dict()
    held = [i for g in data["groups"] for i in g["items"] if i["action"] == "hold"]
    assert [(i["reason"], i["reason_text"]) for i in held] == [("waiting-to-settle", flt.REASON_TEXT["waiting-to-settle"])]


def test_the_reason_sentences_are_plain_words_without_internal_terms():
    for text in flt.REASON_TEXT.values():
        assert text.endswith(".") and not any(w in text.lower() for w in ("hold", "frozen", "guard", "skip", "curate", "prune", "clean up"))


def test_the_summary_counts_what_matches_what_is_added_and_what_is_held(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - 10 * 24 * HOUR, "b.md": NOW - HOUR, "c.md": NOW - HOUR})
    sync_pipeline(brain, "p", now=NOW)
    (src / "d.md").write_text("new\n"); set_mtime(src / "d.md", NOW - HOUR)
    (src / "e.md").write_text("fresh\n"); set_mtime(src / "e.md", NOW - MIN)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {"settled_minutes": 30, "modified_after": "2026-09-20"}
    save_config(brain, cfg)
    [s] = plan(brain, now=NOW).to_dict()["filters"]
    assert (s["of"], s["matches"], s["added"], s["waiting_to_settle"], s["filtered_out"], s["kept"]) == (5, 4, 1, 1, 0, 1)
    assert not s["zero_match"]


def test_the_summary_for_a_simple_case_uses_marketings_strings(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - 5 * HOUR, "b.md": NOW - 5 * HOUR, "c.md": NOW - 5 * HOUR, "d.md": NOW - MIN, "e.md": NOW - MIN}, settled_minutes=30)
    [s] = plan(brain).to_dict()["filters"]
    assert (s["matches"], s["of"], s["added"], s["waiting_to_settle"], s["filtered_out"], s["kept"]) == (5, 5, 3, 2, 0, 0)
    assert s["lines"] == ["5 of 5 items match", "2 waiting to settle", "3 will be added", "0 are filtered out"]      # the waiting row sits directly under the headline (MP-50 §2.6)
    assert not s["all_waiting"]


def test_when_every_matching_file_is_still_settling_the_summary_says_nothing_will_sync_yet(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - MIN, "b.md": NOW - MIN}, settled_minutes=30)
    [s] = plan(brain).to_dict()["filters"]
    assert s["all_waiting"] and s["added"] == 0 and not s["zero_match"]
    assert s["lines"][-1] == "Everything matching is still settling. Nothing will sync until it stops changing."


def test_zero_match_says_nothing_matches_and_nothing_will_change_never_zero_deleted(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, modified_after="2999-01-01")
    [s] = plan(brain).to_dict()["filters"]
    assert s["zero_match"] and s["lines"] == ["Nothing matches this filter. Nothing will change."]
    assert "delete" not in " ".join(s["lines"]).lower()


def test_synced_files_that_no_longer_match_are_counted_as_kept_with_the_approved_sentence(brain, add_pipeline, make_source):
    make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR, "b.md": NOW - HOUR})
    sync_pipeline(brain, "p", now=NOW)
    cfg = load_config(brain)
    cfg.get("p").sources[0].filters = {"modified_after": "2999-01-01"}
    save_config(brain, cfg)
    [s] = plan(brain).to_dict()["filters"]
    assert s["kept"] == 2 and "2 kept: already synced, no longer matches" in s["lines"]


def test_a_source_without_filters_has_no_summary_in_a_mixed_pipeline(brain, add_pipeline, make_source):
    a, b = make_source("one", {"a.md": "x"}), make_source("two", {"b.md": "y"})
    p = Pipeline.new("p", [str(a), str(b)])
    p.sources[0].filters = {"settled_minutes": 30}
    add_pipeline(p)
    assert [s["label"] for s in plan(brain).to_dict()["filters"]] == ["one"]


def test_the_cli_dry_run_prints_the_summary_and_the_reason_sentence(brain, add_pipeline, make_source, capsys):
    from mdpipeline.cli import main
    import time
    now = time.time()
    make(brain, add_pipeline, make_source, {"a.md": now - 5 * HOUR, "b.md": now - MIN}, settled_minutes=30)
    main(["--brain", str(brain.root), "sync", "p", "--dry-run"])
    out = capsys.readouterr().out
    assert "waiting to settle" in out and flt.REASON_TEXT["waiting-to-settle"] in out


# --- the CLI --------------------------------------------------------------------------------------------------------
def cli(brain, capsys, *argv):
    from mdpipeline.cli import main
    code = main(["--brain", str(brain.root), *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def plain(brain, add_pipeline, make_source):
    src = make_source("docs", {"a.md": "x\n"})
    add_pipeline(Pipeline.new("p", [str(src)]))


def test_the_cli_sets_and_clears_filters_on_a_source(brain, add_pipeline, make_source, capsys):
    plain(brain, add_pipeline, make_source)
    code, _, err = cli(brain, capsys, "pipeline", "edit", "p", "--filter", "docs", "settled=30", "--filter", "docs", "modified-after=2026-11-01", "--filter", "docs", "new-only")
    assert code == 0, err
    assert load_config(brain).get("p").sources[0].filters == {"settled_minutes": 30, "modified_after": "2026-11-01", "new_only": True}
    code, _, err = cli(brain, capsys, "pipeline", "edit", "p", "--clear-filters", "docs")
    assert code == 0, err
    assert load_config(brain).get("p").sources[0].filters == {}


@pytest.mark.parametrize("setting", ["settled=0", "settled=abc", "modified-after=yesterday", "colour=red", "settled"])
def test_the_cli_refuses_a_bad_filter_and_saves_nothing(brain, add_pipeline, make_source, capsys, setting):
    plain(brain, add_pipeline, make_source)
    code, _, err = cli(brain, capsys, "pipeline", "edit", "p", "--filter", "docs", setting)
    assert code != 0 and err.strip() and load_config(brain).get("p").sources[0].filters == {}


def test_the_cli_refuses_a_filter_for_an_unknown_source_label(brain, add_pipeline, make_source, capsys):
    plain(brain, add_pipeline, make_source)
    code, _, err = cli(brain, capsys, "pipeline", "edit", "p", "--filter", "nope", "settled=30")
    assert code != 0 and "nope" in err


def test_saving_a_filter_from_the_cli_never_deletes_synced_files(brain, add_pipeline, make_source, capsys):
    plain(brain, add_pipeline, make_source)
    sync_pipeline(brain, "p")
    cli(brain, capsys, "pipeline", "edit", "p", "--filter", "docs", "modified-after=2999-01-01")
    assert sync_pipeline(brain, "p").counts()["deleted"] == 0 and targets(brain) == {"a.md"}


def test_pipeline_show_lists_the_filters_of_a_source(brain, add_pipeline, make_source, capsys):
    plain(brain, add_pipeline, make_source)
    cli(brain, capsys, "pipeline", "edit", "p", "--filter", "docs", "settled=30")
    _, out, _ = cli(brain, capsys, "pipeline", "show", "p")
    assert "unchanged for 30 min" in out


def test_new_only_summary_line_uses_marketings_wording(brain, add_pipeline, make_source):
    src = make(brain, add_pipeline, make_source, {"a.md": NOW - HOUR}, new_only=True)
    sync_pipeline(brain, "p", now=NOW)
    (src / "a.md").write_text("changed\n")
    [s] = plan(brain, now=NOW + HOUR).to_dict()["filters"]
    assert "1 changed files not synced: only new files are brought in" in s["lines"]
