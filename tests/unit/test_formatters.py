from github_telegram_notifier.web.webhook_service.formatters import (
    MAX_COMMIT_MESSAGE,
    MAX_TITLE,
    TELEGRAM_MESSAGE_LIMIT,
    TRUNCATED,
    fit_message,
    format_issues,
    format_pull_request,
    format_push,
    format_release,
)

REPO = {"html_url": "https://github.com/owner/repo", "full_name": "owner/repo"}


def commit(i: int, message: str = "fix bug") -> dict:
    return {
        "id": f"{i:040d}",
        "url": f"https://github.com/owner/repo/commit/{i}",
        "message": message,
    }


def push(commits: list[dict], ref: str = "refs/heads/main") -> dict:
    return {
        "ref": ref,
        "repository": REPO,
        "pusher": {"name": "octocat"},
        "commits": commits,
    }


def pull_request(action: str, merged: bool = False, title: str = "Add X") -> dict:
    return {
        "action": action,
        "repository": REPO,
        "pull_request": {
            "html_url": "https://github.com/owner/repo/pull/7",
            "number": 7,
            "title": title,
            "merged": merged,
            "user": {"login": "octocat"},
        },
    }


class TestPush:
    def test_lists_commits_with_branch_and_pusher(self):
        text = format_push(push([commit(1, "first\n\nbody"), commit(2, "second")]))
        assert "<b>Push</b>" in text
        assert "<code>main</code>" in text
        assert "octocat" in text
        assert "first" in text and "body" not in text
        assert "second" in text

    def test_ignores_a_push_without_commits(self):
        assert format_push(push([])) is None

    def test_shows_five_commits_and_counts_the_rest(self):
        text = format_push(push([commit(i, f"commit {i}") for i in range(8)]))
        assert "commit 4" in text and "commit 5" not in text
        assert "…and 3 more" in text

    def test_escapes_html_from_github(self):
        text = format_push(push([commit(1, "<script>alert(1)</script> & co")]))
        assert "<script>" not in text
        assert "&lt;script&gt;" in text and "&amp; co" in text

    def test_survives_an_empty_commit_message(self):
        assert format_push(push([commit(1, "")])) is not None

    def test_shortens_a_long_commit_message(self):
        text = format_push(push([commit(1, "x" * 5000)]))
        line = text.split("\n")[1]
        assert "x" * (MAX_COMMIT_MESSAGE - 1) + "…" in line
        assert "x" * MAX_COMMIT_MESSAGE not in line


class TestPullRequest:
    def test_opened(self):
        text = format_pull_request(pull_request("opened"))
        assert "Pull request opened" in text and "#7 Add X" in text

    def test_closed_with_merge_is_reported_as_merged(self):
        assert "merged" in format_pull_request(pull_request("closed", merged=True))

    def test_ignores_uninteresting_actions(self):
        assert format_pull_request(pull_request("labeled")) is None

    def test_shortens_a_long_title(self):
        text = format_pull_request(pull_request("opened", title="T" * 1000))
        assert "T" * (MAX_TITLE - 1) + "…" in text
        assert "T" * MAX_TITLE not in text


def test_issues():
    payload = {
        "action": "reopened",
        "repository": REPO,
        "issue": {
            "html_url": "https://github.com/owner/repo/issues/3",
            "number": 3,
            "title": "Crash",
            "user": {"login": "octocat"},
        },
    }
    assert "Issue reopened" in format_issues(payload)
    assert format_issues({**payload, "action": "edited"}) is None


def test_release_falls_back_to_the_tag_name():
    payload = {
        "action": "published",
        "repository": REPO,
        "release": {"html_url": "https://h", "name": None, "tag_name": "v1.0"},
    }
    assert "v1.0" in format_release(payload)
    assert format_release({**payload, "action": "created"}) is None


class TestFitMessage:
    def test_keeps_a_short_message(self):
        assert fit_message("short") == "short"

    def test_drops_whole_lines_and_marks_the_cut(self):
        lines = [f"<b>line {i}</b> " + "y" * 60 for i in range(200)]
        text = fit_message("\n".join(lines))
        kept = text.split("\n")
        assert len(text) <= TELEGRAM_MESSAGE_LIMIT
        assert kept[-1] == TRUNCATED
        # every kept line is a whole original line: no tag is cut open
        assert kept[:-1] == lines[: len(kept) - 1]

    def test_respects_a_custom_limit(self):
        text = fit_message("aaaa\nbbbb\ncccc\ndddd", limit=15)
        assert text == f"aaaa\n{TRUNCATED}"
