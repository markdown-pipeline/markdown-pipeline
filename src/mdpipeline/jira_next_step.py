"""MD-177: the one next-step line the CLI prints under a rejected Jira token (words approved by marketing, MM-202 comment 12342).

The error message states only the cause. This line says what to do, and it fits how the person's token is kept: the app's vault, an environment
variable or a keychain entry. The command in it works as pasted from the folder where the failing command ran: when that folder is not inside the
brain, the global option ``--brain DIR`` is added.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from .brain import Brain
from .config import Source

TOKEN_PAGE = "create a new API token at id.atlassian.com (Security, API tokens)"
# A token typed on the command line is not saved anywhere, so there is no reference to name (marketing, MD-177, 2026-11-23).
TYPED_TOKEN_NEXT_STEP = "Next: check the email, create a new API token at https://id.atlassian.com/manage-profile/security/api-tokens, then run the same command again."


def _quote(text: str) -> str:
    return subprocess.list2cmdline([text]) if sys.platform == "win32" else shlex.quote(text)


def _inside(brain: Brain, cwd: Path) -> bool:
    here, root = cwd.resolve(), brain.root.resolve()
    return here == root or root in here.parents


def auth_next_step(source: Source, pipeline: str, brain: Brain, cwd: Path | None = None) -> str | None:
    """The next-step line for a Jira ``source`` of ``pipeline`` whose token was rejected, or None when the token reference is of no known kind."""
    ref = str(source.options.get("token_ref") or "")
    kind, _, name = ref.partition(":")
    where = Path(cwd) if cwd is not None else Path(os.getcwd())
    program = "mdpipeline" if _inside(brain, where) else f"mdpipeline --brain {_quote(str(brain.root))}"
    pipe = _quote(pipeline)
    if kind == "vault":
        return f"Next: {TOKEN_PAGE}, then run: {program} pipeline edit {pipe} --jira-label {_quote(source.label)} --replace-jira-token"
    if kind == "env" and name:
        return f"Next: {TOKEN_PAGE}, put it in the environment variable {name}, then run: {program} sync {pipe}"
    if kind == "keychain" and name:
        return f"Next: {TOKEN_PAGE}, save it in the keychain entry {name}, then run: {program} sync {pipe}"
    return None
