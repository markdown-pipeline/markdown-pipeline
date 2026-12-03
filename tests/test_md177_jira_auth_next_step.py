"""MD-177 (marketing MM-202, comment 12342): a rejected Jira token. The error says only the cause; the CLI adds exactly one next-step line that
fits how the token is kept (vault, env, keychain), with the real names filled in, and the command works as pasted (``--brain`` when the folder
the person ran from is not inside the brain)."""
import io
import shlex
import subprocess
import sys

import pytest

from fake_jira import FakeJira
from mdpipeline import jira_api, jira_next_step, vault as vault_mod
from mdpipeline.cli import main
from mdpipeline.config import Pipeline, Source, load_config, save_config
from mdpipeline.sources import SourceError
from test_jira_sync import EMAIL, SITE, TOKEN, jira_source


def _quote(text: str) -> str:
    """How the command line quotes one word on this platform (the product prints cmd.exe quoting on Windows)."""
    return subprocess.list2cmdline([text]) if sys.platform == "win32" else shlex.quote(text)


def _split(command: str) -> list[str]:
    """Split a pasted command the way this platform's shell would (backslashes in Windows paths stay)."""
    if sys.platform != "win32":
        return shlex.split(command)
    return [w[1:-1] if len(w) > 1 and w[0] == w[-1] == '"' else w for w in shlex.split(command, posix=False)]

CAUSE = "Jira rejected the email or API token (wrong, expired or revoked)."
TOKEN_PAGE = "create a new API token at id.atlassian.com (Security, API tokens)"
JIRA = ["--jira-label", "jira", "--jira-site", SITE, "--jira-jql", "project = MD"]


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


def cli(capsys, monkeypatch, argv, stdin=None):
    if stdin is not None:
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    try:
        code = main(argv)
    except SystemExit as exc:
        code = exc.code
    out = capsys.readouterr()
    return code, out.out, out.err


def next_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip().startswith("Next:")]


def source_with(ref):
    return Source(SITE, "jira", type="jira", options={"site": SITE, "jql": "project = MD", "email_ref": "env:JIRA_EMAIL", "token_ref": ref})


# ---- AC1: the message states only the cause --------------------------------------------------------------------------
def test_the_error_message_states_only_the_cause(fake, monkeypatch):
    fake.token = "ATATT-OTHER"
    with pytest.raises(SourceError) as exc:
        jira_api.JiraApi(SITE, EMAIL, TOKEN).myself()
    assert str(exc.value) == CAUSE and exc.value.category == "auth"


# ---- AC3 / AC4: the three lines, word for word, with and without --brain -----------------------------------------------
@pytest.mark.parametrize("ref, expected", [
    ("vault:abc123", f"Next: {TOKEN_PAGE}, then run: mdpipeline pipeline edit my-pipe --jira-label jira --replace-jira-token"),
    ("env:JIRA_TOKEN", f"Next: {TOKEN_PAGE}, put it in the environment variable JIRA_TOKEN, then run: mdpipeline sync my-pipe"),
    ("keychain:jira-svc", f"Next: {TOKEN_PAGE}, save it in the keychain entry jira-svc, then run: mdpipeline sync my-pipe"),
])
def test_each_token_kind_gets_marketings_line_word_for_word(brain, ref, expected):
    assert jira_next_step.auth_next_step(source_with(ref), "my-pipe", brain, cwd=brain.root) == expected


@pytest.mark.parametrize("ref, expected", [
    ("vault:abc123", "mdpipeline --brain {b} pipeline edit my-pipe --jira-label jira --replace-jira-token"),
    ("env:JIRA_TOKEN", "mdpipeline --brain {b} sync my-pipe"),
    ("keychain:jira-svc", "mdpipeline --brain {b} sync my-pipe"),
])
def test_outside_the_brain_the_command_carries_the_brain_option(brain, tmp_path, ref, expected):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    line = jira_next_step.auth_next_step(source_with(ref), "my-pipe", brain, cwd=outside)
    assert line.endswith(expected.format(b=_quote(str(brain.root))))


def test_inside_a_subfolder_of_the_brain_no_brain_option_is_added(brain):
    line = jira_next_step.auth_next_step(source_with("env:JIRA_TOKEN"), "my-pipe", brain, cwd=brain.root / "raw")
    assert "--brain" not in line


def test_a_name_with_a_space_is_quoted_so_the_command_works_as_pasted(brain):
    line = jira_next_step.auth_next_step(source_with("env:JIRA_TOKEN"), "my pipe", brain, cwd=brain.root)
    assert _split(line.split("then run: ")[1]) == ["mdpipeline", "sync", "my pipe"]


@pytest.mark.parametrize("ref", ["", "something-else", "env:"])
def test_a_source_without_a_known_reference_gets_no_line(brain, ref):
    assert jira_next_step.auth_next_step(source_with(ref), "p", brain, cwd=brain.root) is None


# ---- the sync command prints exactly one such line, for an env token, from inside and outside the brain ----------------------
@pytest.fixture
def env_pipeline(brain, fake):
    save_config(brain, _config(brain, jira_source()))
    return brain


def _config(brain, source):
    cfg = load_config(brain)
    cfg.pipelines.append(Pipeline("p", [source], name_policy="date-name", guard_threshold_percent=100))
    return cfg


@pytest.mark.parametrize("inside", [True, False])
def test_sync_prints_the_cause_and_exactly_one_next_line_that_works_as_pasted(env_pipeline, fake, capsys, monkeypatch, tmp_path, inside):
    brain = env_pipeline
    here = brain.root if inside else tmp_path
    monkeypatch.chdir(here)
    monkeypatch.setenv("JIRA_TOKEN", "ATATT-REVOKED")
    failing = ["sync", "p"] if inside else ["--brain", str(brain.root), "sync", "p"]
    code, out, err = cli(capsys, monkeypatch, failing)
    assert code == 1 and CAUSE in out + err
    lines = next_lines(out + err)
    assert len(lines) == 1 and ("--brain" in lines[0]) == (not inside)
    assert "Create a new API token and update" not in out + err
    monkeypatch.setenv("JIRA_TOKEN", TOKEN)                       # the person fixed the token, then pastes the command
    printed = _split(lines[0].split("then run: ")[1])
    assert printed[0] == "mdpipeline"
    code, out, err = cli(capsys, monkeypatch, printed[1:])
    assert code == 0, err + out


@pytest.mark.parametrize("inside", [True, False])
def test_the_vault_command_works_as_pasted_and_replaces_the_token(brain, fake, capsys, monkeypatch, tmp_path, app_data, inside):
    cli(capsys, monkeypatch, ["--brain", str(brain.root), "pipeline", "add", "p", *JIRA, "--jira-email", EMAIL, "--jira-stdin"], stdin=TOKEN + "\n")
    fake.token = "ATATT-ROTATED-TOKEN"                            # the old token is now rejected
    monkeypatch.chdir(brain.root if inside else tmp_path)
    failing = ["sync", "p"] if inside else ["--brain", str(brain.root), "sync", "p"]
    code, out, err = cli(capsys, monkeypatch, failing)
    assert code == 1 and CAUSE in out + err
    lines = next_lines(out + err)
    assert len(lines) == 1 and "pipeline edit p --jira-label jira --replace-jira-token" in lines[0] and ("--brain" in lines[0]) == (not inside)
    printed = _split(lines[0].split("then run: ")[1])
    code, out, err = cli(capsys, monkeypatch, printed[1:] + ["--jira-stdin"], stdin="ATATT-ROTATED-TOKEN\n")
    assert code == 0, err + out
    code, out, err = cli(capsys, monkeypatch, ["--brain", str(brain.root), "sync", "p"])
    assert code == 0, err + out


def test_a_saved_source_checked_with_jira_test_gets_the_same_one_line(env_pipeline, fake, capsys, monkeypatch):
    monkeypatch.chdir(env_pipeline.root)
    monkeypatch.setenv("JIRA_TOKEN", "ATATT-REVOKED")
    code, out, err = cli(capsys, monkeypatch, ["jira", "test", "--pipeline", "p", "--source", "jira"])
    assert code == 1 and CAUSE in err
    lines = next_lines(out + err)
    assert len(lines) == 1 and lines[0].endswith("put it in the environment variable JIRA_TOKEN, then run: mdpipeline sync p")


# ---- other categories and the JSON output keep their shape (AC5/AC7) ---------------------------------------------------------
def test_a_network_failure_gets_no_token_line(env_pipeline, fake, capsys, monkeypatch):
    monkeypatch.chdir(env_pipeline.root)
    fake.fail("GET", "/search/jql", status=503, times=5)
    code, out, err = cli(capsys, monkeypatch, ["sync", "p"])
    assert code != 0 and not next_lines(out + err)


def test_json_output_is_unchanged_by_the_next_line(env_pipeline, fake, capsys, monkeypatch):
    monkeypatch.chdir(env_pipeline.root)
    monkeypatch.setenv("JIRA_TOKEN", "ATATT-REVOKED")
    code, out, err = cli(capsys, monkeypatch, ["sync", "p", "--json"])
    assert code == 1 and "Next:" not in out and CAUSE in out


# ---- typed token (no saved source): marketing's line, approved 2026-11-23 (MD-177) ------------------------------------------
TYPED = "Next: check the email, create a new API token at https://id.atlassian.com/manage-profile/security/api-tokens, then run the same command again."


def test_jira_test_with_a_typed_token_gets_the_typed_line(brain, fake, capsys, monkeypatch):
    monkeypatch.setenv("JIRA_TOKEN", "ATATT-WRONG-TOKEN-VALUE")
    code, out, err = cli(capsys, monkeypatch, ["--brain", str(brain.root), "jira", "test", "--jira-site", SITE, "--jira-jql", "project = MD",
                                               "--jira-email", "env:JIRA_EMAIL", "--jira-token", "env:JIRA_TOKEN"])
    assert code == 1 and CAUSE in err and next_lines(out + err) == [TYPED]


def test_pipeline_add_with_a_rejected_typed_token_gets_the_typed_line_and_saves_nothing(brain, fake, capsys, monkeypatch):
    monkeypatch.setenv("JIRA_TOKEN", "ATATT-WRONG-TOKEN-VALUE")
    code, out, err = cli(capsys, monkeypatch, ["--brain", str(brain.root), "pipeline", "add", "p", *JIRA, "--jira-email", "env:JIRA_EMAIL", "--jira-token", "env:JIRA_TOKEN"])
    assert code == 2 and CAUSE in err and next_lines(out + err) == [TYPED] and load_config(brain).get("p") is None


def test_a_non_auth_failure_gets_no_typed_line(brain, fake, capsys, monkeypatch):
    fake.fail("GET", "/myself", status=503, times=1)
    code, out, err = cli(capsys, monkeypatch, ["--brain", str(brain.root), "pipeline", "add", "p", *JIRA, "--jira-email", "env:JIRA_EMAIL", "--jira-token", "env:JIRA_TOKEN"])
    assert code == 2 and not next_lines(out + err)
