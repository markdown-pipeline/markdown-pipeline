"""MD-263 in a real browser: the "Narrow what this source brings in" section of the pipeline editor (MP-50, MWD-20).

Folder sources only here; the Jira pickers follow MD-262. Wording is marketing's (MM-206)."""
import re
import time

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from conftest import write  # noqa: E402
from mdpipeline.config import Pipeline, Source, load_config  # noqa: E402
from test_ui_browser import browser, open_app, page  # noqa: E402,F401
from uihelper import running_ui  # noqa: E402

TITLE = "Narrow what this source brings in"
NEVER_DELETES = "Saving a filter never deletes files you already have."


@pytest.fixture
def world(brain, add_pipeline, make_source):
    docs = make_source("docs")
    now = time.time()
    for i in range(3):
        write(docs / f"old{i}.md", f"old {i}\n", mtime=now - 7200)       # two hours old: settled
    write(docs / "fresh.md", "fresh\n", mtime=now - 30)                   # edited 30 s ago: not settled for 10 minutes
    add_pipeline(Pipeline("p", [Source(str(docs), "docs")], name_policy="original", guard_threshold_percent=100))
    return type("W", (), {"brain": brain, "docs": docs})


def edit(page, name="p"):
    page.locator("li.prow", has_text=name).get_by_role("button", name="Edit").click()
    expect(page.locator("#pv")).to_contain_text("create")


def section(page):
    return page.locator("#w-src0 .narrow")


def toggle(page):
    return page.get_by_role("button", name=re.compile("^" + TITLE))


def test_the_section_is_collapsed_and_shows_no_badge_when_nothing_is_set(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        expect(toggle(page)).to_have_attribute("aria-expanded", "false")
        expect(toggle(page)).not_to_contain_text("condition")
        expect(section(page).get_by_role("radiogroup")).to_be_hidden()
        expect(page.locator("#acts")).not_to_contain_text(NEVER_DELETES)       # nothing set, nothing to reassure about


def test_expanding_shows_three_presets_the_pickers_and_no_active_conditions(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        expect(toggle(page)).to_have_attribute("aria-expanded", "true")
        group = section(page).get_by_role("radiogroup", name="Start from a preset")
        for label in ("Skip notes still being edited (10 min)", "Only notes added from now on", "Only changed in the last 30 days"):
            expect(group.get_by_role("radio", name=label)).to_be_visible()
            expect(group.get_by_role("radio", name=label)).not_to_be_checked()
        expect(section(page).locator(".active")).to_contain_text("none")


def test_the_settle_preset_fills_the_picker_and_the_preview_says_what_would_happen(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Skip notes still being edited (10 min)").check()
        expect(section(page).get_by_role("checkbox", name="Skip notes still being edited", exact=True)).to_be_checked()
        expect(section(page).get_by_label("Minutes without a change")).to_have_value("10")
        expect(page.locator("#pv .fsum")).to_contain_text("4 of 4 items match")
        expect(page.locator("#pv .fsum")).to_contain_text("1 waiting to settle")
        expect(toggle(page)).to_contain_text("1 condition on")


def test_editing_a_picker_after_a_preset_clears_the_preset_and_says_customised(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        radio = section(page).get_by_role("radio", name="Skip notes still being edited (10 min)")
        radio.check()
        section(page).get_by_label("Minutes without a change").fill("30")
        expect(radio).not_to_be_checked()
        expect(section(page).locator(".custom")).to_contain_text("Customised")


def test_the_never_deletes_note_sits_next_to_save_once_a_condition_is_set_and_save_keeps_the_filter(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        expect(page.locator("#acts")).to_contain_text(NEVER_DELETES)
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("#toast")).to_contain_text("p saved")
        assert load_config(world.brain).get("p").sources[0].filters == {"new_only": True}


def test_a_filter_that_lets_nothing_through_warns_plainly_and_save_becomes_save_anyway(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_label("Only changed on or after").fill("2999-01-01")
        expect(page.locator("#pv .fsum")).to_contain_text("Nothing matches this filter. Nothing will change.")
        expect(page.locator("#pv .fsum")).not_to_contain_text("delete")
        save = page.get_by_role("button", name="Save anyway")
        expect(save).to_be_enabled()                                           # zero match can be intended while setting up
        expect(page.get_by_role("button", name="Save", exact=True)).to_have_count(0)


def test_a_bad_number_of_minutes_says_what_to_fix_and_blocks_save(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("checkbox", name="Skip notes still being edited", exact=True).check()
        section(page).get_by_label("Minutes without a change").fill("5000")
        expect(section(page).locator("#n-err0")).to_contain_text("whole number of minutes from 1 to 1440")
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
        section(page).get_by_label("Minutes without a change").fill("45")
        expect(section(page).locator("#n-err0")).to_be_empty()
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()


def test_active_conditions_are_chips_that_can_be_removed_one_by_one_or_all_at_once(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        section(page).get_by_role("checkbox", name="Skip notes still being edited", exact=True).check()
        expect(section(page).locator(".active")).to_contain_text("Only notes added from now on")
        expect(section(page).locator(".active")).to_contain_text("Skip notes edited in the last 10 min")
        expect(toggle(page)).to_contain_text("2 conditions on")
        section(page).get_by_role("button", name="Remove: Only notes added from now on").click()
        expect(section(page).locator(".active")).not_to_contain_text("Only notes added from now on")
        expect(toggle(page)).to_contain_text("1 condition on")
        section(page).get_by_role("button", name="Clear all").click()
        expect(section(page).locator(".active")).to_contain_text("none")
        expect(toggle(page)).not_to_contain_text("condition")


def test_a_saved_filter_shows_collapsed_with_its_count_and_the_note_and_loads_into_the_pickers(page, world):
    cfg = load_config(world.brain)
    cfg.get("p").sources[0].filters = {"settled_minutes": 30}
    from mdpipeline.config import save_config
    save_config(world.brain, cfg)
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        expect(toggle(page)).to_have_attribute("aria-expanded", "false")
        expect(toggle(page)).to_contain_text("1 condition on")
        expect(page.locator("#acts")).to_contain_text(NEVER_DELETES)
        toggle(page).click()
        expect(section(page).get_by_label("Minutes without a change")).to_have_value("30")


def test_save_waits_for_the_preview_of_what_is_on_screen_only_when_a_filter_is_set(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()      # no filter: no wait
        calls = []
        page.on("request", lambda r: calls.append(r.url) if r.url.endswith("/api/preview") else None)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()
        assert calls, "a filter change must have asked for a new preview"


def test_a_failed_preview_blocks_save_and_offers_try_again(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        page.route("**/api/preview", lambda route: route.fulfill(status=500, body='{"error":"boom"}', content_type="application/json"))
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        expect(page.locator("#acts")).to_contain_text("Couldn't count. Nothing is deleted.")
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
        page.unroute("**/api/preview")
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()


def test_the_first_run_screen_does_not_mention_filters(page, brain):
    with running_ui(brain) as ui:
        open_app(page, ui)
        assert "Narrow what" not in page.locator("#main").inner_text()


def test_a_new_pipeline_editor_has_the_section_collapsed_and_no_nudge(page, world):
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        page.get_by_role("button", name=re.compile("New pipeline")).first.click()
        page.get_by_text("+ Add source").click()
        page.get_by_role("button", name="Folder").first.click()
        expect(toggle(page)).to_have_attribute("aria-expanded", "false")
        expect(toggle(page)).not_to_contain_text("condition")


def test_filter_preview_viewed_is_sent_once_per_look_with_buckets_only_and_never_without_consent(page, world, app_data):
    import json
    from mdpipeline import usage
    from mdpipeline.usage import UsageStore

    def queued():
        f = usage.data_dir() / "usage.json"
        entries = json.loads(f.read_text()).get("queue", []) if f.exists() else []
        return [e["properties"] for e in entries if e["event"] == "filter_preview_viewed"]

    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        expect(page.locator("#pv .fsum")).to_be_visible()
        section(page).get_by_role("checkbox", name="Skip notes still being edited", exact=True).check()
        expect(page.locator("#pv .fsum")).to_contain_text("waiting to settle")
        assert queued() == []                                                  # no consent: nothing is even requested
        UsageStore().set_consent("share")
        page.reload()
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        expect(page.locator("#pv .fsum")).to_be_visible()
        section(page).get_by_role("checkbox", name="Skip notes still being edited", exact=True).check()
        expect(page.locator("#pv .fsum")).to_contain_text("waiting to settle")
        got = queued()
        assert len(got) == 1, got
        assert got[0]["source_type"] == "folder" and got[0]["matches_bucket"] == "1-10" and got[0]["held_bucket"] in ("0", "1-10")
        assert "2026" not in json.dumps(got) and "docs" not in json.dumps(got)


def filter_added(sharing_dir=None):
    import json
    from mdpipeline import usage
    f = usage.data_dir() / "usage.json"
    entries = json.loads(f.read_text()).get("queue", []) if f.exists() else []
    return [e["properties"] for e in entries if e["event"] == "filter_added"]


def test_filter_added_says_preset_used_true_when_the_filter_started_from_a_preset(page, world, app_data):
    from mdpipeline.usage import UsageStore
    UsageStore().set_consent("share")
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Only notes added from now on").check()
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("#toast")).to_contain_text("p saved")
    [props] = filter_added()
    assert props["filter_type"] == "new_only" and props["preset_used"] is True


def test_filter_added_says_preset_used_false_when_the_person_used_a_picker(page, world, app_data):
    from mdpipeline.usage import UsageStore
    UsageStore().set_consent("share")
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("checkbox", name="Only notes added from now on").check()
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("#toast")).to_contain_text("p saved")
    [props] = filter_added()
    assert props["preset_used"] is False


def test_when_everything_matching_is_still_settling_the_preview_says_nothing_will_sync_yet(page, world):
    for f in world.docs.glob("old*.md"):
        f.unlink()                                                             # only the file edited 30 s ago is left
    with running_ui(world.brain) as ui:
        open_app(page, ui)
        edit(page)
        toggle(page).click()
        section(page).get_by_role("radio", name="Skip notes still being edited (10 min)").check()
        expect(page.locator("#pv .fsum")).to_contain_text("Everything matching is still settling. Nothing will sync until it stops changing.")
        expect(page.locator("#pv .fsum")).to_contain_text("0 will be added")


# --- Jira pickers (MD-263, after MD-262): status category and priority, presets fill them --------------------------------------
@pytest.fixture
def jira(monkeypatch):
    from fake_jira import FakeJira
    from mdpipeline import jira_api
    from test_jira_sync import EMAIL, TOKEN
    f = FakeJira(site="acme", email=EMAIL, token=TOKEN, display_name="Mia Owner")
    f.add_issue("MD", "shipped", status="Closed", status_category="Done", priority="High")
    f.add_issue("MD", "going", status="In Progress", status_category="In Progress", priority="Low")
    f.add_issue("MD", "waiting", status="To Do", priority="High")
    jira_api.set_transport(f, sleep=lambda s: None)
    monkeypatch.setenv("JIRA_EMAIL", EMAIL)
    monkeypatch.setenv("JIRA_TOKEN", TOKEN)
    yield f
    jira_api.set_transport(None)


def jira_editor(page, ui):
    from test_jira_sync import EMAIL, SITE, TOKEN
    from test_ui_browser import add_source
    open_app(page, ui)
    page.get_by_role("button", name="Advanced setup").first.click()
    add_source(page, "Jira")
    for key, value in dict(site=SITE, jql="project = MD", email=EMAIL, token=TOKEN).items():
        page.locator(f'[data-bind="jira-{key}"]').fill(value)
    page.locator("#f-name").fill("jirap")
    expect(page.locator("#pv")).to_contain_text("create")


def test_jira_section_is_collapsed_and_a_status_category_narrows_the_preview(page, brain, jira):
    with running_ui(brain) as ui:
        jira_editor(page, ui)
        expect(toggle(page)).to_have_attribute("aria-expanded", "false")
        expect(toggle(page)).not_to_contain_text("condition")
        toggle(page).click()
        page.get_by_role("checkbox", name="Done", exact=True).check()
        expect(toggle(page)).to_contain_text("1 condition on")
        expect(page.locator(".fchip")).to_contain_text("Status category: Done")
        expect(page.locator("#pv")).to_contain_text("About 1 of 3 issues match")
        expect(page.locator("#acts")).to_contain_text(NEVER_DELETES)


def test_jira_preset_fills_the_pickers_and_is_saved_as_structured_filters(page, brain, jira):
    with running_ui(brain) as ui:
        jira_editor(page, ui)
        toggle(page).click()
        page.get_by_label("Only high priority").check()
        expect(page.get_by_role("checkbox", name="High", exact=True)).to_be_checked()
        expect(page.locator("#pv")).to_contain_text("About 2 of 3 issues match")
        page.get_by_role("button", name="Save").first.click()
        expect(page.locator("#toast")).to_contain_text("jirap saved")        # the save's own toast, not any other message
    src = load_config(brain).get("jirap").sources[0]
    assert src.filters == {"priority": ["Highest", "High"]}
    assert src.options["jql"] == "project = MD"


def test_jira_editing_a_saved_filter_shows_it_as_a_condition(page, brain, jira):
    with running_ui(brain) as ui:
        jira_editor(page, ui)
        toggle(page).click()
        page.get_by_role("checkbox", name="Done", exact=True).check()
        expect(page.locator("#pv")).to_contain_text("About 1 of 3")
        page.get_by_role("button", name="Save").first.click()
        expect(page.locator("#toast")).to_contain_text("jirap saved")        # the save's own toast, not any other message
        page.reload()
        open_app(page, ui)
        edit(page, "jirap")
        expect(toggle(page)).to_contain_text("1 condition on")


def test_jira_status_names_become_a_status_condition(page, brain, jira):
    with running_ui(brain) as ui:
        jira_editor(page, ui)
        toggle(page).click()
        page.get_by_label("Status names, separated by commas").fill("Closed")
        page.get_by_label("Status names, separated by commas").press("Tab")
        expect(page.locator(".fchip")).to_contain_text("Status: Closed")
        expect(page.locator("#pv")).to_contain_text("About 1 of 3 issues match")


def test_jira_note_warns_only_when_the_query_has_a_status_clause(page, brain, jira):
    with running_ui(brain) as ui:
        jira_editor(page, ui)
        toggle(page).click()
        expect(page.locator("#w-src0 .narrow")).not_to_contain_text("an issue that reopens")
        page.locator('[data-bind="jira-jql"]').fill("project = MD AND status = Closed")
        expect(page.locator("#w-src0 .narrow")).to_contain_text("an issue that reopens is removed from your output folder")
