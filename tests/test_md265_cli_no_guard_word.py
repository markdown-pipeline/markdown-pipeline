"""MD-265: no "guard" in anything the `mdpipeline` CLI shows. The UI dropped the word in MD-264 (MM-207); the CLI uses the same plain words.

Allowed: the two flag NAMES (``--guard-percent``, ``--guard-min-files``): renaming them would break people's scripts. JSON keys are not CLI text."""
import re

import pytest

from mdpipeline.cli import main
from mdpipeline.config import Pipeline
from mdpipeline.engine import sync_pipeline
from mdpipeline.guard import evaluate_guard

WAITING = "Waiting for your OK. This sync would change many files. Review and approve."
FLAG_NAMES = re.compile(r"--guard-(percent|min-files)")


def run(capsys, brain, *argv):
    try:
        code = main(["--brain", str(brain.root), *argv])
    except SystemExit as exc:
        code = exc.code
    out = capsys.readouterr()
    return code, out.out + out.err


def shown(text: str) -> str:
    return FLAG_NAMES.sub("", text)


def no_guard(text: str) -> None:
    assert not re.search(r"(?i)guard", shown(text)), [l for l in shown(text).splitlines() if re.search(r"(?i)guard", l)]


@pytest.fixture
def waiting(brain, add_pipeline, make_source):
    """A pipeline whose next sync is stopped for approval: 10 files synced, 6 then gone from the source."""
    src = make_source("docs", {f"n{i}.md": f"note {i}" for i in range(10)})
    add_pipeline(Pipeline.new("p", [str(src)]))
    sync_pipeline(brain, "p")
    for i in range(6):
        (src / f"n{i}.md").unlink()
    return src


@pytest.mark.parametrize("argv", [["--help"], ["pipeline", "add", "--help"], ["pipeline", "edit", "--help"], ["sync", "--help"], ["cancel", "--help"],
                                  ["status", "--help"], ["state", "rebuild", "--help"], ["pipeline", "--help"]])
def test_help_pages_do_not_say_guard(brain, capsys, argv):
    code, text = run(capsys, brain, *argv)
    assert text.strip(), argv
    no_guard(text)


def test_the_exit_code_help_says_waiting_for_your_ok(brain, capsys):
    _, text = run(capsys, brain, "--help")
    assert "3 waiting for your OK" in " ".join(text.split())


def test_a_sync_that_stops_for_approval_says_waiting_for_your_ok_and_how_to_approve(brain, capsys, waiting):
    code, text = run(capsys, brain, "sync", "p")
    assert code == 3
    no_guard(text)
    assert "Waiting for your OK." in text and "--approve" in text


def test_the_dry_run_and_status_and_show_say_nothing_about_a_guard(brain, capsys, waiting):
    for argv in (["sync", "p", "--dry-run"], ["sync", "p"], ["status"], ["pipeline", "show", "p"], ["pipeline", "list"]):
        _, text = run(capsys, brain, *argv)
        no_guard(text)


def test_show_tells_when_it_waits_for_your_ok_and_the_command_to_approve(brain, capsys, waiting):
    run(capsys, brain, "sync", "p")
    _, text = run(capsys, brain, "pipeline", "show", "p")
    assert "waiting for your ok" in text.lower() and "mdpipeline sync p --approve" in text


def test_the_state_messages_use_plain_words():
    ok = evaluate_guard(1, 10, 40, 5).message
    blocked = evaluate_guard(6, 10, 40, 5).message
    no_guard(ok + " " + blocked)
    assert blocked.startswith(WAITING) and "6 of 10" in blocked and "--approve" in blocked
    assert "1 of 10" in ok


def test_a_bad_threshold_error_uses_plain_words(brain, capsys, make_source):
    src = make_source("docs", {"a.md": "x"})
    code, text = run(capsys, brain, "pipeline", "add", "p", str(src), "--guard-percent", "150")
    assert code == 2 and text.strip()
    no_guard(text)


def test_the_delete_files_help_uses_marketings_wording(brain, capsys):
    _, text = run(capsys, brain, "pipeline", "edit", "--help")
    assert "if that is many files, it waits for your OK first" in " ".join(text.split())
