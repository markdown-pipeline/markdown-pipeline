"""MD-262: Jira content filters (status, status category, priority) on the hold action. Spec: docs/product/2026-11-22_mp45-jira-filter-model.md §4,
decision DS-C-1126-1 (sticky): the filter decides what ENTERS the brain, not what stays current. An issue already synced keeps updating after it
stops matching; an issue that never matched is not created; nothing is ever deleted by a filter."""
import time

import pytest
from fake_jira import FakeJira

from mdpipeline import filters, jira_api
from mdpipeline.config import Pipeline, Source, load_config, save_config
from mdpipeline.engine import sync_pipeline
from mdpipeline.jira_source import JiraSource
from mdpipeline.planner import plan_pipeline
from mdpipeline.state import State
from mdpipeline.validation import validate_pipeline

SITE = "https://acme.atlassian.net"


@pytest.fixture
def fake(monkeypatch):
    f = FakeJira(site="acme", email="me@example.com", token="tok")
    jira_api.set_transport(f, sleep=lambda s: None)
    monkeypatch.setenv("JIRA_EMAIL", "me@example.com")
    monkeypatch.setenv("JIRA_TOKEN", "tok")
    yield f
    jira_api.set_transport(None)


def jira_source(**flt):
    s = Source(SITE, "jira", type="jira", options={"site": SITE, "jql": "project = MD", "email_ref": "env:JIRA_EMAIL", "token_ref": "env:JIRA_TOKEN"})
    s.filters = dict(flt)
    return s


def setup(brain, add_pipeline, **flt):
    add_pipeline(Pipeline("p", [jira_source(**flt)], name_policy="date-name", guard_threshold_percent=100))


def plan(brain):
    return plan_pipeline(brain, load_config(brain).get("p"), State.load(brain).pipeline("p"), now=time.time())


def by_summary(p):
    return {i.display.split(" ", 1)[1].removesuffix(".md"): i for i in p.items()}


def raw_text(brain):
    return "\n".join(p.read_text() for p in (brain.root / "raw").rglob("*.md"))


# --- what enters ---------------------------------------------------------------------------------------------------
def test_status_filter_brings_in_only_matching_issues(brain, add_pipeline, fake):
    fake.add_issue("MD", "open one", status="To Do")
    fake.add_issue("MD", "closed one", status="Closed", status_category="Done")
    setup(brain, add_pipeline, status=["Closed"])
    items = by_summary(plan(brain))
    assert items["closed one"].action == "create"
    assert items["open one"].action == "hold" and items["open one"].reason == filters.FILTERED_OUT and items["open one"].target == ""


def test_status_category_and_priority_filters_combine_with_and(brain, add_pipeline, fake):
    fake.add_issue("MD", "high done", status="Closed", status_category="Done", priority="High")
    fake.add_issue("MD", "low done", status="Closed", status_category="Done", priority="Low")
    fake.add_issue("MD", "high open", priority="High")
    setup(brain, add_pipeline, status_category=["Done"], priority=["High"])
    items = by_summary(plan(brain))
    assert [k for k, i in items.items() if i.action == "create"] == ["high done"]


def test_several_values_for_one_filter_match_any_and_ignore_case(brain, add_pipeline, fake):
    fake.add_issue("MD", "a", status="Closed", status_category="Done")
    fake.add_issue("MD", "b", status="Resolved", status_category="Done")
    fake.add_issue("MD", "c", status="To Do")
    setup(brain, add_pipeline, status=["closed", "RESOLVED"])
    assert sorted(k for k, i in by_summary(plan(brain)).items() if i.action == "create") == ["a", "b"]


def test_no_filter_brings_in_everything_as_before(brain, add_pipeline, fake):
    fake.add_issue("MD", "a")
    fake.add_issue("MD", "b", status="Closed", status_category="Done")
    setup(brain, add_pipeline)
    assert all(i.action == "create" for i in plan(brain).items())


# --- sticky (DS-C-1126-1) --------------------------------------------------------------------------------------------
def test_a_synced_issue_that_leaves_the_filter_keeps_updating(brain, add_pipeline, fake):
    key = fake.add_issue("MD", "was closed", status="Closed", status_category="Done")
    setup(brain, add_pipeline, status=["Closed"])
    sync_pipeline(brain, "p")
    fake.update_issue(key, status="Reopened", status_category="In Progress", summary="was closed")
    p = plan(brain)
    assert by_summary(p)["was closed"].action == "update" and p.counts()["deleted"] == 0
    sync_pipeline(brain, "p")
    assert "Reopened" in raw_text(brain)                   # no false fact: the file shows the current status


def test_an_issue_that_never_matched_stays_out_even_after_others_synced(brain, add_pipeline, fake):
    fake.add_issue("MD", "in", status="Closed", status_category="Done")
    fake.add_issue("MD", "out", status="To Do")
    setup(brain, add_pipeline, status=["Closed"])
    sync_pipeline(brain, "p")
    assert by_summary(plan(brain))["out"].action == "hold"
    assert len(list((brain.root / "raw").rglob("*.md"))) == 1


def test_an_issue_that_leaves_the_base_scope_is_still_deleted_by_the_scope_rule(brain, add_pipeline, fake):
    key = fake.add_issue("MD", "gone", status="Closed", status_category="Done")
    setup(brain, add_pipeline, status=["Closed"])
    sync_pipeline(brain, "p")
    fake.delete_issue(key)
    assert plan(brain).counts()["deleted"] == 1            # deletion detection is free: the base listing no longer has it


def test_a_filter_that_matches_none_of_the_synced_issues_deletes_nothing(brain, add_pipeline, fake):
    fake.add_issue("MD", "a", status="Closed", status_category="Done")
    fake.add_issue("MD", "b", status="Closed", status_category="Done")
    setup(brain, add_pipeline)
    sync_pipeline(brain, "p")
    cfg = load_config(brain)
    p = cfg.get("p")
    p.sources[0].filters = {"status": ["Nonexistent"]}
    save_config(brain, cfg)
    p = plan(brain)
    assert p.counts()["deleted"] == 0
    assert p.to_dict()["filters"][0]["sticky"] == 2          # both were already synced, so they stay current: nothing to hold, nothing to delete


# --- preview summary -----------------------------------------------------------------------------------------------
def test_preview_summary_says_about_and_counts_sticky(brain, add_pipeline, fake):
    k = fake.add_issue("MD", "was closed", status="Closed", status_category="Done")
    fake.add_issue("MD", "match", status="Closed", status_category="Done")
    fake.add_issue("MD", "out", status="To Do")
    setup(brain, add_pipeline, status=["Closed"])
    sync_pipeline(brain, "p")
    fake.update_issue(k, status="Reopened", status_category="In Progress", summary="was closed")
    s = plan(brain).to_dict()["filters"][0]
    assert (s["matches"], s["of"], s["filtered_out"], s["sticky"]) == (1, 3, 1, 1)
    assert s["lines"][0] == "About 1 of 3 issues match"
    assert "1 no longer match but stay up to date" in s["lines"]
    assert "1 are left out" in s["lines"]            # marketing's wording (MM, 2026-11-26)


def test_zero_match_summary_when_nothing_enters(brain, add_pipeline, fake):
    fake.add_issue("MD", "a")
    setup(brain, add_pipeline, status=["Closed"])
    p = plan(brain)
    assert p.zero_match == ["jira"]
    assert p.to_dict()["filters"][0]["zero_match"] is True


# --- stored apart from the JQL, generated JQL, approximate count ---------------------------------------------------------------
def test_filters_are_saved_in_config_apart_from_the_jql(brain, add_pipeline, fake):
    setup(brain, add_pipeline, status=["Closed"], priority=["High"])
    saved = load_config(brain).get("p").sources[0]
    assert saved.filters == {"status": ["Closed"], "priority": ["High"]}
    assert saved.options["jql"] == "project = MD"


def test_generated_jql_quotes_values_and_keeps_order_by_out_of_the_base():
    jql = filters.jira_jql("project = MD ORDER BY updated DESC", {"status": ['Closed', 'Won"t fix'], "priority": ["High"]})
    assert jql == '(project = MD) AND status in ("Closed", "Won\\"t fix") AND priority in ("High") ORDER BY updated DESC'


def test_about_count_uses_the_approximate_count_of_the_generated_jql(brain, add_pipeline, fake):
    fake.add_issue("MD", "a", status="Closed", status_category="Done")
    fake.add_issue("MD", "b")
    src = jira_source(status=["Closed"])
    assert JiraSource(src).filtered_count() == 1


# --- validation -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [{"status": "Closed"}, {"status": []}, {"status": [""]}, {"status": [3]}, {"priority": ["x"] * 51}, {"labels": ["a"]},
                                 {"settled_minutes": 30}])
def test_bad_jira_filters_are_rejected_with_a_plain_message(bad):
    assert filters.validate(bad, "jira")


def test_good_jira_filters_validate():
    assert filters.validate({"status": ["Closed"], "status_category": ["Done"], "priority": ["High"]}, "jira") == []


def test_jira_keys_are_not_valid_on_a_folder():
    assert filters.validate({"status": ["Closed"]}, "folder")


def test_pipeline_validation_accepts_jira_filters_and_rejects_bad_ones(brain):
    ok = Pipeline("p", [jira_source(status=["Closed"])])
    assert not [e for e in validate_pipeline(brain, load_config(brain), ok).errors if e.code == "bad-filter"]
    bad = Pipeline("p", [jira_source(status="Closed")])
    assert [e for e in validate_pipeline(brain, load_config(brain), bad).errors if e.code == "bad-filter"]


# --- CLI ------------------------------------------------------------------------------------------------------------------
def test_cli_filter_settings_for_jira_parse_into_name_lists():
    from mdpipeline.cli import filter_words, parse_filter_setting

    assert parse_filter_setting("status=Done,Closed") == ("status", ["Done", "Closed"])
    assert parse_filter_setting("status-category=Done") == ("status_category", ["Done"])
    assert parse_filter_setting("priority=High") == ("priority", ["High"])
    assert filter_words({"status": ["Done"], "priority": ["High"]}) == "only issues whose status is Done; only issues whose priority is High"


def test_cli_rejects_an_empty_jira_filter_name():
    from mdpipeline.cli import UsageError, parse_filter_setting

    with pytest.raises(UsageError):
        parse_filter_setting("status=,")


def test_jira_filter_events_carry_the_filter_name_never_a_value(monkeypatch):
    from mdpipeline import usage, usage_hooks

    sent = []
    monkeypatch.setattr(usage, "emit", lambda name, **kw: sent.append((name, kw)))
    usage_hooks._filter_events({}, {"status": ["Secret Status"]}, "jira", "later")
    assert sent == [("filter_added", {"source_type": "jira", "filter_type": "status", "mode": "structured", "entry_point": "later", "n_filters_bucket": sent[0][1]["n_filters_bucket"]})]
    assert "Secret" not in repr(sent)


# --- editor round trip (MD-263) -------------------------------------------------------------------------------------------------
JIRA_DRAFT = {"type": "jira", "label": "jira", "site": "https://x.atlassian.net", "jql": "project = MD", "email_ref": "e", "token_ref": "t"}


def test_editor_draft_carries_jira_filters_into_the_pipeline_and_back():
    from mdpipeline.uieditor import draft_to_pipeline, pipeline_to_draft
    p = draft_to_pipeline({"name": "p", "sources": [{**JIRA_DRAFT, "filters": {"status_category": ["Done"]}}]})
    assert p.sources[0].filters == {"status_category": ["Done"]}
    assert pipeline_to_draft(p)["sources"][0]["filters"] == {"status_category": ["Done"]}


def test_editor_draft_without_jira_filters_has_none():
    from mdpipeline.uieditor import draft_to_pipeline, pipeline_to_draft
    p = draft_to_pipeline({"name": "p", "sources": [dict(JIRA_DRAFT)]})
    assert p.sources[0].filters == {} and "filters" not in pipeline_to_draft(p)["sources"][0]
