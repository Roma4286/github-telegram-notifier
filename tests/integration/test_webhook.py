import hashlib
import hmac
import json

from github_telegram_notifier.config import GITHUB_WEBHOOK_PATH, settings
from github_telegram_notifier.web.webhook_service.formatters import (
    TELEGRAM_MESSAGE_LIMIT,
)

from .conftest import random_chat_id

REPO_URL = "https://github.com/owner/repo"


def push_payload(url: str = REPO_URL, commits: int = 1, message: str = "fix") -> dict:
    return {
        "ref": "refs/heads/main",
        "repository": {"html_url": url, "full_name": url.split("github.com/")[1]},
        "pusher": {"name": "octocat"},
        "commits": [
            {"id": f"{i:040d}", "url": f"{url}/commit/{i}", "message": message}
            for i in range(commits)
        ],
    }


async def send(client, event: str, payload: dict, *, secret: str | None = None):
    body = json.dumps(payload).encode()
    key = (secret or settings.github_webhook_secret).encode()
    signature = "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()
    return await client.post(
        GITHUB_WEBHOOK_PATH,
        content=body,
        headers={
            "X-GitHub-Event": event,
            "X-Hub-Signature-256": signature,
            "Content-Type": "application/json",
        },
    )


async def subscribe(client, user, chat_id: int, events: list[str]) -> None:
    r = await client.post(
        "/api/subscriptions",
        headers=user.headers,
        json={
            "telegram_chat_id": chat_id,
            "repository_url": REPO_URL,
            "title": "t",
            "events": events,
        },
    )
    assert r.status_code == 200, r.text


async def test_unsigned_or_wrongly_signed_requests_are_rejected(client, publisher):
    r = await send(client, "push", push_payload(), secret="wrong")
    assert r.status_code == 401

    r = await client.post(
        GITHUB_WEBHOOK_PATH, content=b"{}", headers={"X-GitHub-Event": "push"}
    )
    assert r.status_code == 401
    assert publisher.sent == []


async def test_ping(client):
    r = await send(client, "ping", {"zen": "hi"})
    assert r.json() == {"status": "pong"}


async def test_unsupported_events_are_ignored(client, publisher):
    r = await send(client, "star", {"action": "created"})
    assert r.json()["status"] == "ignored"
    assert publisher.sent == []


async def test_event_goes_only_to_chats_subscribed_to_it(
    client, make_user, link_chat, publisher
):
    alice = await make_user(github_token="a")
    bob = await make_user(github_token="b")
    alice_chat_id, bob_chat_id = random_chat_id(), random_chat_id()
    await subscribe(client, alice, await link_chat(alice, alice_chat_id), ["push"])
    await subscribe(client, bob, await link_chat(bob, bob_chat_id), ["issues"])

    r = await send(client, "push", push_payload())

    assert r.json() == {"status": "ok", "chats": 1}
    [(chat_ids, text)] = publisher.sent
    assert chat_ids == [alice_chat_id]
    assert "<b>Push</b>" in text


async def test_repository_url_case_does_not_matter(client, user, link_chat, publisher):
    chat_id = random_chat_id()
    await subscribe(client, user, await link_chat(user, chat_id), ["push"])

    await send(client, "push", push_payload(url="https://github.com/OWNER/Repo"))

    assert publisher.sent[0][0] == [chat_id]


async def test_event_of_an_unknown_repository_reaches_nobody(client, publisher):
    r = await send(client, "push", push_payload(url="https://github.com/x/unknown"))
    assert r.json() == {"status": "ok", "chats": 0}
    assert publisher.sent == []


async def test_long_message_fits_into_telegram(client, user, link_chat, publisher):
    await subscribe(client, user, await link_chat(user), ["push"])

    await send(client, "push", push_payload(commits=50, message="m" * 10_000))

    [(_, text)] = publisher.sent
    assert len(text) <= TELEGRAM_MESSAGE_LIMIT
