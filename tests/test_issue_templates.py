"""MD-258: GitHub issue forms for the public repo. Wording approved by marketing in MM-205 (2026-11-25).

They live under .github/ISSUE_TEMPLATE/ in this (private) tree, because scripts/sync_public.py makes the public tree equal to it: a file added
only in the public clone would be deleted by the next release sync. Only .github/workflows/ is never synced (DEV-11)."""
import importlib.util
import subprocess
from pathlib import Path

import pytest
import yaml

APP = Path(__file__).resolve().parent.parent
DIR = APP / ".github" / "ISSUE_TEMPLATE"
TOP_TEXT = "Please don't paste tokens, issue text or file contents. The error message from the app is enough."
PUBLIC_DOCS = "https://github.com/markdown-pipeline/markdown-pipeline/blob/main/docs/"


def load(name: str) -> dict:
    return yaml.safe_load((DIR / name).read_text(encoding="utf-8"))


def fields(form: dict) -> dict[str, dict]:
    return {b["id"]: b for b in form["body"] if b["type"] != "markdown"}


def label(block: dict) -> str:
    return block["attributes"]["label"]


@pytest.mark.parametrize("name", ["bug_report.yml", "source_request.yml"])
def test_each_form_has_the_one_line_approved_top_text_first(name):
    form = load(name)
    first = form["body"][0]
    assert first["type"] == "markdown" and first["attributes"]["value"].strip() == TOP_TEXT and "\n" not in first["attributes"]["value"].strip()
    assert form["name"] and form["description"]


def test_bug_report_asks_for_version_install_os_source_what_happened_and_an_optional_error():
    f = fields(load("bug_report.yml"))
    assert [label(b) for b in f.values()] == ["App version", "How did you install it?", "Operating system", "Source type", "What happened?", "Error message shown"]
    assert "mdpipeline --version" in f["version"]["attributes"]["description"]
    assert f["install_method"]["attributes"]["options"] == ["install.sh", "pip", "uvx", "MCP Registry"]
    assert f["os"]["attributes"]["options"] == ["Linux", "WSL 2", "macOS", "Other"]
    assert f["source_type"]["attributes"]["options"] == ["Jira", "Folder", "None yet"]


def test_only_the_version_and_what_happened_are_required():
    f = fields(load("bug_report.yml"))
    required = {k for k, b in f.items() if (b.get("validations") or {}).get("required")}
    assert required == {"version", "what_happened"}


def test_the_error_field_tells_the_user_to_remove_names_and_tokens_before_pasting():
    error = fields(load("bug_report.yml"))["error"]["attributes"]
    assert error["placeholder"] == "Remove names and any token before pasting."


def test_source_request_asks_only_which_tool_and_what_you_would_do_with_it():
    f = fields(load("source_request.yml"))
    assert [label(b) for b in f.values()] == ["Which tool?", "What would you do with it?"]
    assert all(b["type"] in ("input", "textarea") for b in f.values())


def test_blank_issues_are_off_and_the_three_help_links_use_plain_names_and_point_at_real_docs():
    cfg = load("config.yml")
    assert cfg["blank_issues_enabled"] is False
    links = {c["name"]: c["url"] for c in cfg["contact_links"]}
    assert links == {"Install help": PUBLIC_DOCS + "troubleshooting-install.md",
                     "Jira token help": PUBLIC_DOCS + "troubleshooting-jira-token.md",
                     "Agent connection help": PUBLIC_DOCS + "troubleshooting-agent.md"}
    assert all((APP / "docs" / url.rsplit("/", 1)[1]).is_file() for url in links.values())
    assert all(c["about"] for c in cfg["contact_links"])


def test_the_templates_make_no_response_time_claim():
    text = " ".join(p.read_text(encoding="utf-8").lower() for p in DIR.iterdir())
    assert "within" not in text and "respond" not in text and "response time" not in text


def test_the_templates_are_tracked_so_the_release_sync_carries_them_to_the_public_repo():
    spec = importlib.util.spec_from_file_location("sync_public", APP / "scripts" / "sync_public.py")
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    want = sync.wanted(APP)
    for name in ("bug_report.yml", "source_request.yml", "config.yml"):
        assert f".github/ISSUE_TEMPLATE/{name}" in want, f"{name} is not tracked (git add it)"
    assert not any(p.startswith(".github/workflows/") for p in want)       # the private workflows still never go public


def test_no_workflow_was_added_for_the_templates():
    assert sorted(p.name for p in (APP / ".github" / "workflows").iterdir()) == ["linux-tests.yml", "publish-pypi.yml", "windows-tests.yml"]
