"""MD-254 (marketing MM-203, strings word for word): the "Jira rejected your API token" card gives one fix. One sentence with a link to the
Atlassian API tokens page, and exactly two actions: Replace token (primary, opens the editor on the token field) and Sync now."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from fake_jira import FakeJira  # noqa: E402
from mdpipeline import jira_api  # noqa: E402
from mdpipeline.config import Pipeline, Source, load_config, save_config  # noqa: E402
from mdpipeline.engine import sync_pipeline  # noqa: E402
from mdpipeline.jirasetup import apply_typed  # noqa: E402
from mdpipeline.uiactivity import _connector_error  # noqa: E402
from test_jira_sync import EMAIL, SITE, TOKEN, jira_source  # noqa: E402
from test_ui_browser import browser, open_app, page  # noqa: E402,F401
from uihelper import running_ui  # noqa: E402

URL = "https://id.atlassian.com/manage-profile/security/api-tokens"
FIX = "To fix it, create a new token on your Atlassian API tokens page, then press Replace token and paste it."
ERROR = "Jira rejected the email or API token (wrong, expired or revoked)."
NEW_TOKEN = "ATATT-NEW-TOKEN-VALUE"


@pytest.fixture
def fake(monkeypatch):
    f = FakeJira(site="acme", email=EMAIL, token=TOKEN, display_name="Mia Owner")
    for n in range(3):
        f.add_issue("MD", f"issue {n}")
    jira_api.set_transport(f, sleep=lambda s: None)
    monkeypatch.setenv("JIRA_EMAIL", EMAIL)
    monkeypatch.setenv("JIRA_TOKEN", TOKEN)
    yield f
    jira_api.set_transport(None)


def vault_pipeline(brain):
    pipeline = Pipeline("p", [Source(SITE, "jira", type="jira", options={"site": SITE, "jql": "project = MD", "_email": EMAIL, "_token": TOKEN})],
                        name_policy="date-name", guard_threshold_percent=100)
    apply_typed(pipeline)
    cfg = load_config(brain)
    cfg.pipelines.append(pipeline)
    save_config(brain, cfg)


def card_of(page):
    return page.locator('.ecard:not([data-card="import"])')


def test_vault_error_card_strings_are_the_marketing_ones(brain, fake):
    vault_pipeline(brain)
    src = load_config(brain).get("p").sources[0]
    c = _connector_error(src, {"error": ERROR, "category": "auth"})
    assert c["kind_title"] == "Jira rejected your API token"
    assert c["error"] == ERROR
    assert c["next_step"] == FIX
    assert c["link"] == {"text": "Atlassian API tokens page", "url": URL}


def test_card_has_one_fix_sentence_with_a_link_and_exactly_two_actions(page, brain, fake):
    vault_pipeline(brain)
    fake.token = "ATATT-ROTATED"
    assert sync_pipeline(brain, "p", trigger="ui").result == "error"
    with running_ui(brain) as ui:
        open_app(page, ui, "activity")
        card = card_of(page)
        expect(card.locator("h3")).to_contain_text("p: Jira rejected your API token")
        expect(card).to_contain_text(ERROR)
        expect(card).to_contain_text("Nothing it owns was deleted.")
        expect(card).to_contain_text(FIX)
        link = card.get_by_role("link", name="Atlassian API tokens page")
        expect(link).to_have_attribute("href", URL)
        expect(link).to_have_attribute("target", "_blank")
        expect(card.locator(".row-acts button")).to_have_text(["Replace token", "Sync now"])
        expect(card.locator(".row-acts button").first).to_have_class("btn sm primary")
        expect(card).not_to_contain_text("Edit pipeline")
        expect(card).not_to_contain_text("variable or keychain")


def test_replace_token_opens_the_editor_on_the_token_field_and_ends_with_sync_now(page, brain, fake):
    vault_pipeline(brain)
    fake.token = NEW_TOKEN                                                       # the person has made a new token in Atlassian; the saved one is now wrong
    assert sync_pipeline(brain, "p", trigger="ui").result == "error"
    with running_ui(brain) as ui:
        open_app(page, ui, "activity")
        card_of(page).get_by_role("button", name="Replace token").click()
        field = page.locator('[data-bind="jira-token"]')
        expect(page.locator(".jirarow label.jf", has=field).locator("span").first).to_have_text("New API token")
        expect(field).to_be_focused()
        field.fill(NEW_TOKEN)
        page.get_by_role("button", name="Save").first.click()
        expect(card_of(page)).to_contain_text("Jira accepted the new token. Sync now to bring this pipeline up to date.")
        expect(card_of(page).locator(".row-acts button")).to_have_text(["Sync now"])
        card_of(page).get_by_role("button", name="Sync now").click()
        expect(page.locator("#toast")).to_contain_text("synced")
        assert NEW_TOKEN not in page.content()
