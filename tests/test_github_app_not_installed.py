"""MD-158: when GitHub says "not found" for a repository or branch the token is valid for, the likely cause is that the App isn't installed on it."""
import pytest

from mdpipeline.engine import sync_pipeline
from mdpipeline.github_api import GitHubApi
from mdpipeline.status import only_missing_sources
from mdpipeline.target import TargetError

INSTALL_URL = "https://github.com/apps/markdown-pipeline/installations/new"
APP_FIRST = "Most likely the Markdown Pipeline App isn't installed on this repo."
WHERE = 'check the repository name and the branch in "Where the files go".'


@pytest.fixture
def api(gh):
    return GitHubApi("ghp_SECRETSECRETSECRET", transport=gh.fake)


@pytest.mark.parametrize("call", [
    lambda a: a.repo("acme/hidden"),
    lambda a: a.branch("acme/hidden", "main"),
    lambda a: a.head("acme/hidden", "main"),
    lambda a: a.branches("acme/hidden"),
])
def test_ac1_a_hidden_repository_names_the_app_first_with_the_install_link(api, call):
    with pytest.raises(TargetError) as exc:
        call(api)
    message = str(exc.value)
    assert APP_FIRST in message and INSTALL_URL in message
    assert exc.value.category == "app-not-installed"


def test_ac2_the_same_message_also_names_the_repository_name_and_branch_second(api):
    with pytest.raises(TargetError) as exc:
        api.repo("acme/hidden")
    message = str(exc.value)
    assert message.index(APP_FIRST) < message.index("repository name")
    assert "branch" in message[message.index("repository name"):]
    assert "acme/hidden" in message


def test_other_not_found_answers_keep_their_own_message(gh, api):
    with pytest.raises(TargetError) as exc:
        api.blob("acme/brain", "0" * 40)
    assert "Not found" in str(exc.value) and "isn't installed" not in str(exc.value) and exc.value.category == "error"


def test_ac3_a_run_stopped_by_the_missing_install_is_needs_you_amber_not_error():
    assert only_missing_sources({"result": "error", "category": "app-not-installed", "errors": []}) is True
    assert only_missing_sources({"result": "error", "category": "network", "errors": []}) is False


def test_ac3_a_sync_on_a_repo_the_app_cannot_see_writes_nothing_and_says_needs_you(gh):
    from mdpipeline.config import load_config
    from mdpipeline.pipelineview import status_view
    from mdpipeline.uiactivity import activity_view

    gh.pipeline("p", {"a.md": "A"})
    head = gh.fake.head()
    gh.fake.fail("GET", "/git/ref/heads/main", status=404, times=5, message="Not Found")
    res = sync_pipeline(gh.brain, "p", trigger="cli")
    assert res.result == "error" and res.category == "app-not-installed"
    assert APP_FIRST in res.message and INSTALL_URL in res.message
    gh.fake._failures.clear()
    assert gh.fake.head() == head and not [r for r in gh.fake.requests if r[0] in ("POST", "PATCH")]
    assert status_view(gh.brain, load_config(gh.brain).get("p"))["needs_you"] is True
    cards = [c for c in activity_view(gh.brain)["needs_you"] if c["kind"] == "target"]
    assert [c["category"] for c in cards] == ["app-not-installed"] and INSTALL_URL in cards[0]["message"]
    assert cards[0]["title"] and cards[0]["next_step"]


def test_ac2_with_the_install_confirmed_a_wrong_name_gets_a_message_about_the_name(gh, monkeypatch):
    """Where the API can tell the two apart (a sign-in token: the App's repositories are listed), the message is only about the name."""
    from mdpipeline import github_signin, targetconfig
    from mdpipeline.targetconfig import GitHubSpec

    monkeypatch.setattr(github_signin, "installation_for", lambda api, repo: {"id": 1, "permissions": {"contents": "write"}})
    spec = GitHubSpec("acme/typo", "env:BRAIN_TOKEN", "main", auth="sign-in")
    api = GitHubApi("ghp_SECRETSECRETSECRET", transport=gh.fake)
    monkeypatch.setattr(api, "user", lambda: "me")
    with pytest.raises(TargetError) as exc:
        targetconfig.test_connection(spec, api)
    assert "isn't installed" not in str(exc.value) and "acme/typo" in str(exc.value) and "name" in str(exc.value).lower()


def test_ac2_with_the_install_missing_the_sign_in_message_is_the_story_wording(gh, monkeypatch):
    from mdpipeline import github_signin, targetconfig
    from mdpipeline.targetconfig import GitHubSpec

    monkeypatch.setattr(github_signin, "installation_for", lambda api, repo: None)
    api = GitHubApi("ghp_SECRETSECRETSECRET", transport=gh.fake)
    monkeypatch.setattr(api, "user", lambda: "me")
    with pytest.raises(TargetError) as exc:
        targetconfig.test_connection(GitHubSpec("acme/brain", "env:BRAIN_TOKEN", "main", auth="sign-in"), api)
    assert APP_FIRST in str(exc.value) and exc.value.category == "app-not-installed"


# marketing's exact copy (MM review of MD-158 / MD-227) ---------------------------------------------------------------
def test_the_message_is_marketings_text_with_no_period_after_the_link(api):
    with pytest.raises(TargetError) as exc:
        api.repo("acme/hidden")
    assert str(exc.value) == ("GitHub can't find repository acme/hidden. Most likely the Markdown Pipeline App isn't installed on this repo. "
                              f"Install it here: {INSTALL_URL}\nIf it is installed, check the repository name and the branch in \"Where the files go\".")


def test_the_needs_you_card_title_and_next_step_are_marketings_text(gh):
    from mdpipeline.targetmessages import NEXT_STEPS

    assert NEXT_STEPS["app-not-installed"] == (
        "Install the Markdown Pipeline App on this repo",
        f"Nothing was written or deleted. Install the App on this repository, then Sync now: {INSTALL_URL}\n"
        "If it is installed, check the repository name and the branch in \"Where the files go\".")


@pytest.mark.parametrize("branch, expected", [
    ("dev", "GitHub can't find branch 'dev' in acme/typo. Check the repository name and the branch in \"Where the files go\"."),
    ("", "GitHub can't find acme/typo. Check the repository name and the branch in \"Where the files go\"."),
])
def test_ac2_wrong_name_with_the_install_confirmed_is_marketings_text(gh, monkeypatch, branch, expected):
    from mdpipeline import github_signin, targetconfig
    from mdpipeline.targetconfig import GitHubSpec

    monkeypatch.setattr(github_signin, "installation_for", lambda api, repo: {"id": 1, "permissions": {"contents": "write"}})
    api = GitHubApi("ghp_SECRETSECRETSECRET", transport=gh.fake)
    monkeypatch.setattr(api, "user", lambda: "me")
    with pytest.raises(TargetError) as exc:
        targetconfig.test_connection(GitHubSpec("acme/typo", "env:BRAIN_TOKEN", branch, auth="sign-in"), api)
    assert str(exc.value) == expected
