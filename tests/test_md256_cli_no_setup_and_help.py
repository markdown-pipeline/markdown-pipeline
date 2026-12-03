"""MD-256: the CLI with nothing set up points to `mdpipeline start`; help says "output folder" (MM-203 strings, word for word)."""
import pytest

from mdpipeline import cli
from mdpipeline.brain import BrainError, find_brain


def test_no_setup_message_is_the_three_marketing_lines(tmp_path):
    with pytest.raises(BrainError) as exc:
        find_brain(tmp_path)
    cwd = tmp_path.resolve()
    assert str(exc.value).splitlines() == [
        f"Nothing is set up here yet (no output folder in {cwd} or above it).",
        "To set up in the app, run: mdpipeline start",
        "To set up from the command line, run: mdpipeline init in the folder where your files should go.",
    ]


@pytest.mark.parametrize("command", ["status", "sync", "connect"])
def test_commands_without_setup_exit_2_and_name_start_first(command, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    argv = [command] if command != "sync" else ["sync", "p"]
    assert cli.main(argv) == 2
    err = capsys.readouterr().err
    assert err.index("mdpipeline start") < err.index("mdpipeline init")


def help_text(capsys, *argv) -> str:
    with pytest.raises(SystemExit):
        cli.main([*argv, "--help"])
    return " ".join(capsys.readouterr().out.split())


def test_top_level_help_names_start_first_then_init(capsys):
    text = help_text(capsys)
    assert ("Keep Markdown copies of your Jira issues and folders in an output folder, with the source of each file. "
            "First command after installing: mdpipeline start (opens the app and sets everything up). "
            "From the command line instead: run mdpipeline init in your output folder, add a pipeline, dry-run, then sync.") in text


def test_brain_option_help(capsys):
    assert "output folder (default: the output folder set up at or above the current directory)" in help_text(capsys)


def test_pipeline_remove_help(capsys):
    assert "remove a pipeline (its files STAY in the output folder, no longer updated, unless --purge)" in help_text(capsys, "pipeline")


def test_status_help_line(capsys):
    assert "per pipeline: last run, result, counts, conflicts, whether it waits for your OK, and time since the last successful sync" in help_text(capsys)


def test_brain_folder_help(capsys):
    assert "move back to the output folder itself" in help_text(capsys, "pipeline", "change-target")


def all_help(capsys) -> str:
    texts = [help_text(capsys)]
    for sub in ("init", "status", "sync", "connect", "ui", "start", "mcp-config"):
        try:
            texts.append(help_text(capsys, sub))
        except SystemExit:
            pass
    return "\n".join(texts)


def test_help_never_says_brain(capsys):
    import re
    text = all_help(capsys)
    text = text.replace("stop using a brain", "")          # forget-brain's help is marketing's MM-202 wording, pinned verbatim by test_forget_brain.py
    assert not re.search(r"(?<!-)\bbrains?\b", text, re.I)
