"""MD-194: `mdpipeline forget-brain [DIR]` makes the app stop using a brain. Marketing's words (MM-202, comment 12343) are pinned verbatim."""
import shutil

import pytest

from mdpipeline import vault
from mdpipeline.brain import init_brain
from mdpipeline.cli import main
from mdpipeline.config import Pipeline
from mdpipeline.schedulestore import SchedulerStore, register_brain

HELP = "stop using a brain: the app forgets it (no scheduled syncs, not listed in status). Its files and vault secrets stay."


def registered() -> list[str]:
    return SchedulerStore().read()["brains"]


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_help_line_is_marketings_words(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    assert HELP in " ".join(out.split())


def test_forgets_a_registered_brain_and_says_so(brain, capsys):
    register_brain(brain)
    code, out, _ = run(capsys, "forget-brain", str(brain.root))
    assert code == 0
    assert out.strip() == (f"Forgotten: {brain.root}. The app no longer syncs or lists it. "
                           "Its files are still there, and your vault secrets are unchanged.")
    assert str(brain.root) not in registered()


def test_dir_defaults_to_the_current_brain_like_dash_dash_brain(brain, capsys):
    register_brain(brain)
    code, out, _ = run(capsys, "--brain", str(brain.root), "forget-brain")
    assert code == 0 and f"Forgotten: {brain.root}." in out
    assert str(brain.root) not in registered()


def test_other_brains_stay_registered(brain, tmp_path, capsys):
    other = init_brain(tmp_path / "other", create=True)
    register_brain(brain)
    register_brain(other)
    run(capsys, "forget-brain", str(brain.root))
    assert registered() == [str(other.root)]


def test_its_runtime_bookkeeping_goes_with_it(brain, capsys):
    register_brain(brain)
    with SchedulerStore().update() as data:
        data["runtime"][str(brain.root)] = {"planned_version": "0.1.1"}
    run(capsys, "forget-brain", str(brain.root))
    assert str(brain.root) not in SchedulerStore().read()["runtime"]


def test_files_and_vault_secrets_are_untouched(brain, add_pipeline, capsys):
    secret_id = vault.default_vault().add("github-token", "keep me", "ghp_" + "a" * 36)
    (brain.root / "notes.md").write_text("mine", encoding="utf-8")
    register_brain(brain)
    before = sorted(p.relative_to(brain.root).as_posix() for p in brain.root.rglob("*"))
    code, _, _ = run(capsys, "forget-brain", str(brain.root))
    assert code == 0
    assert sorted(p.relative_to(brain.root).as_posix() for p in brain.root.rglob("*")) == before
    assert (brain.root / "notes.md").read_text(encoding="utf-8") == "mine"
    assert any(s.id == secret_id for s in vault.default_vault().list())


def test_refused_while_pipelines_remain_and_nothing_changes(brain, add_pipeline, tmp_path, capsys):
    for name in ("alpha", "beta"):
        p = Pipeline.new(name, [])
        p.destination = {"type": "directory", "path": str(tmp_path / name)}
        add_pipeline(p)
    register_brain(brain)
    code, out, err = run(capsys, "forget-brain", str(brain.root))
    assert code != 0 and out == ""
    assert err.strip() == (f"{brain.root} still has 2 pipeline(s): alpha, beta. "
                           "Remove them first with: mdpipeline pipeline remove <name> (their files stay). Nothing was changed.")
    assert str(brain.root) in registered()


def test_a_brain_the_app_does_not_know_is_not_registered(brain, capsys):
    code, out, err = run(capsys, "forget-brain", str(brain.root))
    assert code != 0 and out == ""
    assert err.strip() == f"{brain.root} is not a brain the app knows, so there is nothing to forget."


def test_a_folder_that_does_not_exist_and_was_never_registered_is_not_registered(tmp_path, capsys):
    gone = tmp_path / "never"
    code, _, err = run(capsys, "forget-brain", str(gone))
    assert code != 0 and "is not a brain the app knows" in err


def test_works_on_a_brain_whose_folder_no_longer_exists(brain, capsys):
    register_brain(brain)
    root = str(brain.root)
    shutil.rmtree(root)
    code, out, _ = run(capsys, "forget-brain", root)
    assert code == 0 and f"Forgotten: {root}." in out
    assert root not in registered()
