"""MD-255 AC1/AC2 (marketing MM-203, strings word for word): a row whose problem has a button on its Needs-you card names that button."""
import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from mdpipeline import notices  # noqa: E402
from mdpipeline.engine import sync_pipeline  # noqa: E402
from test_release_gate_view_mode import break_it, world  # noqa: E402,F401
from test_ui_browser import browser, open_app, page  # noqa: E402,F401
from uihelper import running_ui  # noqa: E402

NAME = "gh_jira"


@pytest.fixture
def expired(world, monkeypatch):
    monkeypatch.setattr(notices, "os_notify", lambda title, body: True)
    break_it(world, "sign-in-expired", monkeypatch)
    assert sync_pipeline(world.brain, NAME, trigger="ui").category == "sign-in-expired"
    return world


def test_home_row_names_the_button_not_a_terminal_command(page, expired):
    with running_ui(expired.brain) as ui:
        open_app(page, ui)
        row = page.locator(f'[data-pipeline="{NAME}"]')
        expect(row.locator(".status")).to_contain_text("Sign-in expired. Use Sign in again above.")
        expect(row.locator(".errline")).to_have_text(
            "Your GitHub sign-in expired or was revoked. Nothing it owns was deleted. Use Sign in again above.")
        text = row.inner_text()
        assert "Run: mdpipeline" not in text and "mdpipeline pipeline sign-in" not in text and "See Activity" not in text


def test_the_state_row_says_which_button_to_use(expired):
    with running_ui(expired.brain) as ui:
        _, state = ui.get("/api/state")
    row = {r["name"]: r for r in state["pipelines"]}[NAME]
    assert row["row_action"] == "Sign in again"
    assert row["summary"] == "Sign-in expired. Use Sign in again above."


def test_the_pipeline_view_status_has_no_terminal_command(page, expired):
    with running_ui(expired.brain) as ui:
        open_app(page, ui)
        page.evaluate(f"location.hash = '#/pipeline/{NAME}'")
        expect(page.locator("#v-summary")).to_have_text("Sign-in expired. Use Sign in again above.")
        expect(page.locator('[data-need="target"]').get_by_role("button", name="Sign in again")).to_be_visible()


def test_jira_token_rejected_row_says_use_replace_token_above(page, brain):
    from test_md254_jira_token_card import fake as _fake, vault_pipeline   # noqa: F401
    from fake_jira import FakeJira
    from mdpipeline import jira_api
    from test_jira_sync import EMAIL, TOKEN

    f = FakeJira(site="acme", email=EMAIL, token=TOKEN, display_name="Mia Owner")
    f.add_issue("MD", "one")
    jira_api.set_transport(f, sleep=lambda s: None)
    try:
        vault_pipeline(brain)
        f.token = "ATATT-ROTATED"
        assert sync_pipeline(brain, "p", trigger="ui").result == "error"
        with running_ui(brain) as ui:
            open_app(page, ui)
            line = page.locator('[data-pipeline="p"] .errline')
            expect(line).to_contain_text("Nothing it owns was deleted. Use Replace token above.")
            expect(line).not_to_contain_text("See Activity")
    finally:
        jira_api.set_transport(None)
