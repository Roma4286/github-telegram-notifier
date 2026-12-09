import pytest

from github_telegram_notifier.github_urls import normalize_repo_url, parse_repo_url


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/Owner/Repo",
        "https://github.com/owner/repo/",
        "https://github.com/owner/repo.git",
        "https://github.com/owner/repo.git/",
        "  github.com/OWNER/REPO  ",
        "http://www.github.com/owner/repo",
    ],
)
def test_normalizes_every_form_of_a_repository_url(url):
    assert normalize_repo_url(url) == "https://github.com/owner/repo"
    assert parse_repo_url(url) == "owner/repo"


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/owner",
        "https://github.com/",
        "https://gitlab.com/owner/repo",
        "https://github.com/owner/repo/tree/main",
        "not a url",
        "",
    ],
)
def test_rejects_urls_that_are_not_a_repository(url):
    with pytest.raises(ValueError, match="Not a GitHub repository URL"):
        normalize_repo_url(url)
