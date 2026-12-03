"""MD-146: plain words for where the files go (the "output folder"), and copy that describes the real behaviour."""
from pathlib import Path

JS = (Path(__file__).parent.parent / "src" / "mdpipeline" / "ui_static" / "app.js").read_text()


def test_target_folder_hint_describes_where_files_go_not_a_fixed_raw_folder():
    assert "Its <code>raw/</code> folder receives the files" not in JS
    assert "The folder your files go to. Inside it, files follow" in JS and "Where the files go" in JS


def test_conflict_card_uses_complete_sentences_about_the_output_folder():
    assert "Edited in your output folder since the last sync" in JS
    assert "${sentence(c.reason || \"Edited in your output folder since the last sync\")} Force replaces" in JS
    assert "Force replaces your edits in the output folder with the source version." in JS


def test_removal_texts_say_the_files_are_kept_and_no_longer_updated():
    assert JS.count("kept in your output folder; this pipeline no longer updates them") >= 2


def test_mcp_card_says_what_the_agent_can_and_cannot_do():
    assert ("Lets your agent search, read and list your files and run a sync. It cannot change your sources or approve a blocked sync.") in JS


# MD-160 / MM-124: one name per setting in the pipeline editor.
def _count(s: str) -> int:
    return JS.count(s)


def test_editor_destination_field_is_where_the_files_go():
    assert 'id="l-dest">Where the files go</span>' in JS


def test_where_the_files_land_never_comes_back_in_the_editor():
    assert "Where the files land" not in JS


def test_where_the_files_go_labels_only_the_destination_field():
    assert 'for="f-template">Where the files go' not in JS
    assert _count(">Where the files go<") == 1


def test_template_field_is_folder_structure_with_marketing_hint():
    assert 'for="f-template">Folder structure' in JS
    assert ("(optional) How files are arranged inside the folder or repo above. "
            "Empty keeps each file's own subfolders, starting at the top.") in JS
    assert "Folder layout inside your output folder" not in JS


def test_target_folder_hint_and_name_policy_hint_use_the_new_name():
    assert 'files follow "Folder structure" below.' in JS
    assert "folders come from Folder structure." in JS
    assert 'files follow "Where the files go"' not in JS
    assert "folders come from the target path" not in JS


def test_destination_radios_match_the_first_run_words():
    assert "A folder on this computer</label>" in JS
    assert "Your team's GitHub repo</label>" in JS


def test_view_mode_uses_the_same_names():
    assert 'dl("Where the files go", viewDest' in JS
    assert 'dl("Folder structure"' in JS
    assert 'dl("Target path"' not in JS
