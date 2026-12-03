"""MD-255 AC3 (marketing MM-203, strings word for word): Settings -> Background sync, outdated past the restart window, has a Restart it button."""
import time

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

import mdpipeline  # noqa: E402
from mdpipeline import background  # noqa: E402
from test_ui_browser import browser, open_app, page  # noqa: E402,F401
from test_ui_browser_background_outdated import open_settings  # noqa: E402
from uihelper import running_ui  # noqa: E402


@pytest.fixture
def old_process(monkeypatch):
    """A background process running 0.1.17 while 0.1.18 is installed, past the restart window."""
    monkeypatch.setattr(mdpipeline, "__version__", "0.1.18")
    monkeypatch.setattr(background, "is_running", lambda: True)
    state = {"version": "0.1.17"}
    monkeypatch.setattr(background, "running_version", lambda: state["version"])
    background.mark_restart_requested(time.time() - background.RESTART_PENDING_SECONDS - 5)
    return state


def test_outdated_line_drops_the_terminal_sentence_and_offers_the_button(page, brain, old_process):
    with running_ui(brain) as ui:
        open_app(page, ui)
        open_settings(page)
        expect(page.locator("#bg-outdated")).to_have_text("On, but still running the older version 0.1.17 (installed: 0.1.18).")
        expect(page.locator("#bg-settings").get_by_role("button", name="Restart it")).to_be_visible()
        expect(page.locator("#bg-settings")).to_contain_text("In a terminal: mdpipeline schedule background restart")


def test_restart_it_restarts_the_process_and_ends_on_running_now(page, brain, old_process, monkeypatch):
    calls = []

    def fake_restart(**kw):
        calls.append(kw)
        old_process["version"] = "0.1.18"
        background.mark_restart_requested(0)
        return "restarting"

    monkeypatch.setattr(background, "restart", fake_restart)
    with running_ui(brain) as ui:
        open_app(page, ui)
        open_settings(page)
        page.get_by_role("button", name="Restart it").click()
        expect(page.locator("#bg-settings")).to_contain_text("On, and running now.", timeout=15000)
        expect(page.locator("#bg-outdated")).to_have_count(0)
    assert calls == [{}]


def test_a_failed_restart_gives_one_plain_next_step_and_try_again(page, brain, old_process, monkeypatch):
    monkeypatch.setattr(background, "restart", lambda **kw: "could-not-stop")
    with running_ui(brain) as ui:
        open_app(page, ui)
        open_settings(page)
        page.get_by_role("button", name="Restart it").click()
        failed = page.locator("#bg-restart-failed")
        expect(failed).to_contain_text("Background sync didn't restart. Try again, or run the command below in a terminal.")
        expect(failed.get_by_role("button", name="Try again")).to_be_visible()
        expect(page.locator("#bg-settings")).to_contain_text("In a terminal: mdpipeline schedule background restart")
