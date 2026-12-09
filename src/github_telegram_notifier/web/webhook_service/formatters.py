from collections.abc import Callable
from html import escape
from typing import Any

TELEGRAM_MESSAGE_LIMIT = 4096
TRUNCATED = "…and more"
# GitHub text has no length limit: keep every line far below the message limit
MAX_TITLE = 200
MAX_COMMIT_MESSAGE = 100


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def fit_message(text: str, limit: int = TELEGRAM_MESSAGE_LIMIT) -> str:
    """Drops trailing lines that do not fit into a Telegram message.

    Cuts only between lines: every line is complete HTML, so a cut inside
    one could leave an unclosed tag that Telegram rejects.
    """
    if len(text) <= limit:
        return text
    kept: list[str] = []
    size = len(TRUNCATED)
    for line in text.split("\n"):
        if size + len(line) + 1 > limit:
            break
        kept.append(line)
        size += len(line) + 1
    return "\n".join([*kept, TRUNCATED])


def _link(url: str, text: str) -> str:
    return f'<a href="{escape(url, quote=True)}">{escape(text)}</a>'


def format_push(p: dict[str, Any]) -> str | None:
    commits = p.get("commits") or []
    if not commits:
        return None
    repo = p["repository"]
    branch = p["ref"].removeprefix("refs/heads/")
    lines = [
        (
            f"<b>Push</b> to {_link(repo['html_url'], repo['full_name'])} "
            f"(<code>{escape(branch)}</code>), by {escape(p['pusher']['name'])}"
        )
    ]
    for c in commits[:5]:
        message = _short((c["message"].splitlines() or [""])[0], MAX_COMMIT_MESSAGE)
        lines.append(f"• {_link(c['url'], c['id'][:7])} {escape(message)}")
    if len(commits) > 5:
        lines.append(f"…and {len(commits) - 5} more")
    return "\n".join(lines)


def format_pull_request(p: dict[str, Any]) -> str | None:
    action = p["action"]
    pr = p["pull_request"]
    if action == "closed" and pr.get("merged"):
        action = "merged"
    elif action not in {"opened", "closed", "reopened"}:
        return None
    return (
        f"<b>Pull request {escape(action)}</b> in {escape(p['repository']['full_name'])}\n"
        f"{_link(pr['html_url'], f'#{pr["number"]} {_short(pr["title"], MAX_TITLE)}')}\n"
        f"Author: {escape(pr['user']['login'])}"
    )


def format_issues(p: dict[str, Any]) -> str | None:
    action = p["action"]
    if action not in {"opened", "closed", "reopened"}:
        return None
    issue = p["issue"]
    return (
        f"<b>Issue {escape(action)}</b> in {escape(p['repository']['full_name'])}\n"
        f"{_link(issue['html_url'], f'#{issue["number"]} {_short(issue["title"], MAX_TITLE)}')}\n"
        f"Author: {escape(issue['user']['login'])}"
    )


def format_release(p: dict[str, Any]) -> str | None:
    if p["action"] != "published":
        return None
    rel = p["release"]
    name = _short(rel.get("name") or rel["tag_name"], MAX_TITLE)
    return (
        f"<b>New release</b> in {escape(p['repository']['full_name'])}\n"
        f"{_link(rel['html_url'], name)}"
    )


FORMATTERS: dict[str, Callable[[dict[str, Any]], str | None]] = {
    "push": format_push,
    "pull_request": format_pull_request,
    "issues": format_issues,
    "release": format_release,
}
