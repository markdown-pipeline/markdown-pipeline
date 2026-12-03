"""MD-209: `mdpipeline update` says "Already on version X" when uv installed nothing newer (marketing's words, MM-202 comment 12344, verbatim),
and never claims it without both versions. Fake uv and a fake interpreter: no network."""
import subprocess
import sys

import pytest

from mdpipeline import install_info, lifecycle
from mdpipeline.cli import main

pytestmark = pytest.mark.windows_unsupported("on Windows `update` hands the work to a detached PowerShell helper (MD-183); this is the POSIX run-it-inline path")

CONFIG_TAIL = "Your configuration, vault and files are unchanged."
PIN_HINT = "Nothing to upgrade\nhint: `mdpipeline` is pinned to `0.1.15` (use `uv tool install mdpipeline@latest` to upgrade to a newer version)\n"


@pytest.fixture
def update(monkeypatch, capsys):
    """update(versions=[before, after], uv_output="", method="uv") -> (code, out, err, ran): `versions` are what the interpreter answers, in order."""
    def _run(versions, uv_output="", method="uv"):
        monkeypatch.setattr(install_info, "install_method", lambda: method)
        monkeypatch.setattr(lifecycle, "update_command", lambda m: ["uv", "tool", "upgrade", "mdpipeline"])
        monkeypatch.setattr(lifecycle, "run_command", lambda command: lifecycle.CommandExit(0, uv_output))
        answers, ran = list(versions), []

        def fake_run(argv, **kw):
            if "-c" in argv:
                version = answers.pop(0)
                if version is None:
                    return subprocess.CompletedProcess(argv, 1, stdout="")
                return subprocess.CompletedProcess(argv, 0, stdout=f"{version}\n")
            ran.append(argv)
            return subprocess.CompletedProcess(argv, 0)

        monkeypatch.setattr(subprocess, "run", fake_run)
        code = main(["update"])
        out = capsys.readouterr()
        return code, out.out, out.err, ran

    return _run


RESTART = [sys.executable, "-m", "mdpipeline", "schedule", "background", "restart"]


def test_unchanged_without_a_pin_says_there_was_nothing_newer(update):
    code, out, _, _ = update(["0.1.15", "0.1.15"], "Nothing to upgrade\n")
    assert code == 0
    assert f"Already on version 0.1.15: there was nothing newer to install. {CONFIG_TAIL}" in out.splitlines()


def test_unchanged_with_a_pin_says_so_and_gives_the_command(update):
    _, out, _, _ = update(["0.1.15", "0.1.15"], PIN_HINT)
    assert ("Already on version 0.1.15: this install is pinned to that version, so nothing newer was installed. "
            "To get the newest version, run: uv tool install mdpipeline@latest") in out.splitlines()


def test_a_different_command_in_uvs_own_hint_wins(update):
    hint = "Nothing to upgrade\nhint: `mdpipeline` is pinned to `0.1.15`; run `uv tool install mdpipeline --reinstall --upgrade` to upgrade\n"
    _, out, _, _ = update(["0.1.15", "0.1.15"], hint)
    assert "To get the newest version, run: uv tool install mdpipeline --reinstall --upgrade" in out
    assert "@latest" not in out


@pytest.mark.parametrize("uv_output", ["Nothing to upgrade\n", PIN_HINT])
def test_unchanged_has_no_updated_line_no_restart_and_no_word_about_it(update, uv_output):
    _, out, err, ran = update(["0.1.15", "0.1.15"], uv_output)
    assert "Updated" not in out + err and ran == []
    assert "restart" not in (out + err).lower() and "background" not in (out + err).lower()


def test_a_changed_version_keeps_todays_line_and_restarts(update):
    _, out, _, ran = update(["0.1.15", "0.1.16"], "Updated mdpipeline v0.1.15 -> v0.1.16\n")
    assert f"Updated to version 0.1.16. {CONFIG_TAIL}" in out.splitlines()
    assert "Already on" not in out and ran == [RESTART]


@pytest.mark.parametrize("versions", [[None, "0.1.15"], ["0.1.15", None], [None, None]])
def test_an_unreadable_version_before_or_after_never_says_already_on(update, versions):
    _, out, _, ran = update(versions, "Nothing to upgrade\n")
    assert "Already on" not in out
    assert "Updated" in out and ran == [RESTART]


@pytest.mark.parametrize("method", ["uvx", "registry"])
def test_a_cache_clean_is_not_an_upgrade_so_it_never_says_already_on(update, method):
    _, out, _, _ = update(["0.1.15", "0.1.15"], "", method=method)
    assert "Already on" not in out
