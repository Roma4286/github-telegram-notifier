from collections.abc import Callable
from html import escape
from typing import Any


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
        message = c["message"].splitlines()[0]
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
        f"{_link(pr['html_url'], f'#{pr["number"]} {pr["title"]}')}\n"
        f"Author: {escape(pr['user']['login'])}"
    )


def format_issues(p: dict[str, Any]) -> str | None:
    action = p["action"]
    if action not in {"opened", "closed", "reopened"}:
        return None
    issue = p["issue"]
    return (
        f"<b>Issue {escape(action)}</b> in {escape(p['repository']['full_name'])}\n"
        f"{_link(issue['html_url'], f'#{issue["number"]} {issue["title"]}')}\n"
        f"Author: {escape(issue['user']['login'])}"
    )


def format_release(p: dict[str, Any]) -> str | None:
    if p["action"] != "published":
        return None
    rel = p["release"]
    name = rel.get("name") or rel["tag_name"]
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
