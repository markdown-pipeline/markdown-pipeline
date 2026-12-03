"""MD-261: content-free filter events (MP-50 §Events, D-SF-6). Never a value, path, date or minute count; only with the user's consent."""
import json
import os

import pytest

from mdpipeline import usage, usage_hooks
from mdpipeline.config import Pipeline, load_config
from mdpipeline.engine import sync_pipeline
from mdpipeline.usage import UsageStore
from mdpipeline.usage_events import EVENTS

NAMES = ("filter_added", "filter_removed", "filter_preview_viewed", "filter_saved_zero_match")


@pytest.fixture
def sharing():
    UsageStore().set_consent("share")


def sent(*names) -> list[tuple[str, dict]]:
    entries = json.loads((usage.data_dir() / "usage.json").read_text()).get("queue", [])
    own = lambda props: {k: v for k, v in props.items() if k not in ("app_version", "deployment", "session_id", "is_internal")}      # noqa: E731
    return [(e["event"], own(e["properties"])) for e in entries if e["event"] in (names or NAMES)]


def pipe(make_source, **filters):
    src = make_source("docs", {"a.md": "x\n", "b.md": "y\n"})
    p = Pipeline.new("p", [str(src)])
    p.sources[0].filters = dict(filters)
    return p


def test_the_four_filter_events_are_on_the_allowlist():
    assert all(n in EVENTS for n in NAMES)


def test_creating_a_pipeline_with_a_filter_sends_filter_added_for_first_setup(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, settled_minutes=45))
    [(name, props)] = sent("filter_added")
    assert props["source_type"] == "folder" and props["filter_type"] == "settled" and props["mode"] == "structured"
    assert props["entry_point"] == "first_setup" and props["n_filters_bucket"] == "1-10"


def test_adding_a_filter_later_sends_filter_added_with_entry_point_later(sharing, make_source):
    old = pipe(make_source)
    new = pipe(make_source, new_only=True, modified_after="2026-11-01")
    usage_hooks.pipeline_updated(old, new)
    got = sorted(p["filter_type"] for _, p in sent("filter_added"))
    assert got == ["modified_after", "new_only"] and all(p["entry_point"] == "later" for _, p in sent("filter_added"))


def test_removing_a_filter_sends_filter_removed(sharing, make_source):
    usage_hooks.pipeline_updated(pipe(make_source, settled_minutes=30, new_only=True), pipe(make_source, new_only=True))
    [(_, props)] = sent("filter_removed")
    assert props["filter_type"] == "settled" and props["n_filters_bucket"] == "1-10"


def test_changing_only_the_value_of_a_filter_sends_nothing(sharing, make_source):
    usage_hooks.pipeline_updated(pipe(make_source, settled_minutes=30), pipe(make_source, settled_minutes=60))
    assert sent("filter_added", "filter_removed") == []


def test_no_event_carries_a_value_a_path_a_date_or_a_minute_count(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, settled_minutes=47, modified_after="2026-11-01", new_only=True))
    blob = json.dumps(sent())
    assert "2026" not in blob and "47" not in blob and "docs" not in blob and "/" not in blob.replace("1-10", "")


def test_nothing_is_sent_without_consent(make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, settled_minutes=45))
    assert sent() == []


def test_a_pipeline_without_filters_sends_no_filter_event(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source))
    assert sent() == []


def test_saving_a_filter_that_matches_nothing_sends_saved_zero_match(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, modified_after="2999-01-01"))
    [(_, props)] = sent("filter_saved_zero_match")
    assert props == {"source_type": "folder"}


def test_saving_a_filter_that_matches_something_sends_no_zero_match(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, modified_after="2000-01-01"))
    assert sent("filter_saved_zero_match") == []


def test_a_cli_dry_run_of_a_filtered_pipeline_sends_filter_preview_viewed_with_buckets_only(sharing, brain, add_pipeline, make_source, capsys):
    from mdpipeline.cli import main
    p = pipe(make_source, modified_after="2999-01-01")
    add_pipeline(p)
    main(["--brain", str(brain.root), "sync", "p", "--dry-run"])
    [(_, props)] = sent("filter_preview_viewed")
    assert props == {"source_type": "folder", "matches_bucket": "0", "held_bucket": "1-10"}


def test_a_dry_run_without_filters_sends_no_filter_preview_event(sharing, brain, add_pipeline, make_source, capsys):
    from mdpipeline.cli import main
    add_pipeline(pipe(make_source))
    main(["--brain", str(brain.root), "sync", "p", "--dry-run"])
    assert sent("filter_preview_viewed") == []


def test_filter_added_carries_preset_used_only_when_the_ui_says_so(sharing, make_source):
    p = pipe(make_source, new_only=True)
    p.sources[0].preset_used = True
    usage_hooks.pipeline_created(1, p)
    [(_, props)] = sent("filter_added")
    assert props["preset_used"] is True
    assert "preset_used" not in {k for _, q in sent("filter_removed") for k in q}


def test_a_cli_filter_has_no_preset_used(sharing, make_source):
    usage_hooks.pipeline_created(1, pipe(make_source, new_only=True))
    [(_, props)] = sent("filter_added")
    assert "preset_used" not in props
