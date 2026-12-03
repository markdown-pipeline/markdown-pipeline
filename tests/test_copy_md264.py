"""MD-264 (MP-51 copy pass), wording approved by marketing in MM-207 (2026-11-25).

The conflict-card sentence is only allowed because it is TRUE: the engine tests below prove that doing nothing keeps the edit
and skips the file on every later sync."""
import re
from pathlib import Path

from mdpipeline.config import Pipeline
from mdpipeline.engine import sync_pipeline

JS = (Path(__file__).parent.parent / "src" / "mdpipeline" / "ui_static" / "app.js").read_text()
DO_NOTHING = "If you do nothing, your edit stays as it is, and the sync skips this file."
WAITING = "Waiting for your OK. This sync would change many files. Review and approve."


def user_visible_js() -> str:
    """The text a user can read in app.js: comments, ${...} code, attribute values and object keys are removed."""
    text = re.sub(r"/\*.*?\*/", "", JS, flags=re.S)
    text = re.sub(r"(?m)^\s*//.*$", "", text)
    for _ in range(6):                                            # nested ${ ... } expressions, innermost first
        text = re.sub(r"\$\{[^${}]*\}", "", text)
    text = re.sub(r"""\b[\w-]+="[^"]*"|\bguard\w*\s*[:=(.&]|\.guard\w*|\bguard\w*\)|\bguard,""", "", text)
    return text


def test_include_and_exclude_have_plain_words_placeholders_and_one_helper_line():
    assert 'placeholder="e.g. notes/ and docs/ only"' in JS
    assert 'placeholder="e.g. skip drafts/ and archive/"' in JS
    assert JS.count("Leave empty to bring in everything.") >= 1


def test_the_word_guard_is_not_shown_to_the_user_anywhere_in_the_app():
    hits = [m.group(0) for m in re.finditer(r"[^\n]{0,40}\bguard(?:ed)?\b[^\n]{0,40}", user_visible_js(), flags=re.I)
            if not re.search(r"(kind|bind) ===", m.group(0))]
    assert hits == [], hits


def test_the_row_banner_and_card_use_the_approved_waiting_for_your_ok_wording():
    assert "Waiting for your OK" in JS
    assert "blocked by the guard" not in JS and "stopped at the guard" not in JS and "stop at the guard" not in JS


def test_the_conflict_card_says_what_happens_if_you_do_nothing():
    assert DO_NOTHING in JS
    assert "Force replaces your edits in the output folder with the source version." in JS      # MD-146 sentence is kept


def _setup(brain, add_pipeline, make_source):
    src = make_source("docs", {"a.md": "alpha\n", "b.md": "beta\n"})
    add_pipeline(Pipeline.new("p", [str(src)]))
    sync_pipeline(brain, "p")
    a = next(Path(brain.root).rglob("a.md"))
    a.write_text(a.read_text() + "MY EDIT\n")
    return src, a


def test_doing_nothing_keeps_the_edit_and_skips_the_file_on_every_sync(brain, add_pipeline, make_source):
    src, a = _setup(brain, add_pipeline, make_source)
    (src / "a.md").write_text("alpha v2\n")
    (src / "b.md").write_text("beta v2\n")
    for _ in range(3):
        res = sync_pipeline(brain, "p")
        assert res.counts()["conflicts"] == 1
        assert "MY EDIT" in a.read_text() and "alpha v2" not in a.read_text()
    assert "beta v2" in next(Path(brain.root).rglob("b.md")).read_text()      # the other files still sync


def test_doing_nothing_keeps_the_edit_even_when_the_source_file_is_deleted(brain, add_pipeline, make_source):
    src, a = _setup(brain, add_pipeline, make_source)
    (src / "a.md").unlink()
    sync_pipeline(brain, "p")
    assert a.exists() and "MY EDIT" in a.read_text()


def test_removed_folder_notes_say_a_big_delete_waits_for_your_ok_without_implying_small_ones_are_kept():
    """MM-207 follow-up (2026-11-25): the old wording could read as if deletion happens only when it is big."""
    assert JS.count("(if that is many files, it waits for your OK first)") == 2
    assert "a big change waits for your OK first" not in JS
