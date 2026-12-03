"""MD-253: the first run's 30/90-day Jira window is pinned to the save date, so a quiet issue is never deleted for being quiet."""
from datetime import date, datetime, timedelta, timezone

import pytest

from mdpipeline import firstrun, jira_picker
from test_jira_sync import env, fake, raw_files  # noqa: F401  (fixtures)

SETUP = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)


def _setup_on(monkeypatch, fake, jql_for):
    """A person saves the Jira source on SETUP; the stored query is whatever the first run builds for that day."""
    fake.now = SETUP
    monkeypatch.setattr(firstrun, "today_utc", lambda: SETUP.date())
    return jql_for()


@pytest.mark.parametrize("days", [30, 90])
@pytest.mark.parametrize("via", ["picker", "default"])
def test_a_quiet_issue_is_not_deleted_when_the_clock_moves_on(env, fake, monkeypatch, days, via):
    fake.now = SETUP - timedelta(days=20)
    fake.add_issue("MD", "Quiet one")                       # issue A, last updated 20 days before setup
    jql = _setup_on(monkeypatch, fake, (lambda: jira_picker.build_jql(["MD"], days, True)) if via == "picker" else
                    (lambda: firstrun.default_jql()))
    e = env(jql=jql, name_policy="original", guard_threshold_percent=100)
    assert e.sync().counts()["deleted"] == 0 and len(raw_files(e.brain)) == 1
    fake.now = SETUP + timedelta(days=40)                   # nobody touches A for 40 more days
    res = e.sync()
    assert res.counts()["deleted"] == 0 and len(raw_files(e.brain)) == 1


def test_a_new_issue_after_setup_still_comes_in(env, fake, monkeypatch):
    jql = _setup_on(monkeypatch, fake, lambda: jira_picker.build_jql(["MD"], 30, True))
    e = env(jql=jql, name_policy="original")
    fake.add_issue("MD", "First")
    e.sync()
    fake.now = SETUP + timedelta(days=40)
    fake.add_issue("MD", "Brand new")
    res = e.sync()
    assert res.counts()["deleted"] == 0 and len(raw_files(e.brain)) == 2


def test_the_window_is_a_utc_date_in_jiras_form(monkeypatch):
    monkeypatch.setattr(firstrun, "today_utc", lambda: date(2026, 11, 22))
    assert firstrun.default_jql() == 'updated >= "2026-08-24" ORDER BY updated DESC'


def test_today_utc_is_the_utc_date():
    assert firstrun.today_utc() == datetime.now(timezone.utc).date()


def test_all_time_has_no_date_clause():
    assert jira_picker.build_jql(["MD"], None, True) == "project in (MD) ORDER BY updated DESC"


def test_a_hand_written_query_is_stored_as_written():
    d = firstrun.build_draft({"source": "jira", "site": "acme", "jql": "updated >= -7d ORDER BY updated DESC"})
    assert d["sources"][0]["jql"] == "updated >= -7d ORDER BY updated DESC"


def test_a_first_run_without_a_query_stores_the_pinned_default(monkeypatch):
    monkeypatch.setattr(firstrun, "today_utc", lambda: date(2026, 11, 22))
    d = firstrun.build_draft({"source": "jira", "site": "acme"})
    assert d["sources"][0]["jql"] == 'updated >= "2026-08-24" ORDER BY updated DESC'
