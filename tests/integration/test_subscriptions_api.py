REPO_URL = "https://github.com/owner/repo"


async def subscribe(client, user, chat_id: int, events=("push",), **extra):
    body = {
        "telegram_chat_id": chat_id,
        "repository_url": REPO_URL,
        "title": "main",
        "events": list(events),
        **extra,
    }
    return await client.post("/api/subscriptions", headers=user.headers, json=body)


def codes(subscription: dict) -> list[str]:
    return sorted(event["code"] for event in subscription["events"])


async def test_events_reference(client):
    r = await client.get("/api/events")
    assert {"push", "pull_request", "issues", "release"} <= {
        event["code"] for event in r.json()
    }


async def test_subscribe_adds_the_repository_with_a_webhook(
    client, user, link_chat, github
):
    chat_id = await link_chat(user)

    r = await subscribe(client, user, chat_id, events=["push", "issues"])

    assert r.status_code == 200
    sub = r.json()
    assert sub["telegram_chat"]["id"] == chat_id
    assert sub["github_repository"]["url"] == REPO_URL
    assert sub["github_repository"]["webhook_id"] is not None
    assert codes(sub) == ["issues", "push"]
    assert github.calls == [("create", "owner/repo")]


async def test_subscribing_again_updates_the_same_subscription(client, user, link_chat):
    chat_id = await link_chat(user)
    first = (await subscribe(client, user, chat_id)).json()

    r = await subscribe(client, user, chat_id, events=["release"], title="new")

    assert r.json()["id"] == first["id"]
    assert r.json()["title"] == "new"
    assert codes(r.json()) == ["release"]
    assert (
        len((await client.get("/api/subscriptions", headers=user.headers)).json()) == 1
    )


async def test_unknown_or_no_events_are_rejected(client, user, link_chat):
    chat_id = await link_chat(user)
    r = await subscribe(client, user, chat_id, events=["push", "nope"])
    assert r.status_code == 422
    assert "nope" in r.json()["detail"]
    assert (await subscribe(client, user, chat_id, events=[])).status_code == 422


async def test_another_users_chat_cannot_be_subscribed(client, make_user, link_chat):
    alice = await make_user(github_token="a")
    bob = await make_user(github_token="b")
    bobs_chat = await link_chat(bob)

    r = await subscribe(client, alice, bobs_chat)

    assert r.status_code == 404


async def test_update_events_and_title(client, user, link_chat):
    sub = (await subscribe(client, user, await link_chat(user))).json()

    r = await client.patch(
        f"/api/subscriptions/{sub['id']}",
        headers=user.headers,
        json={"events": ["pull_request", "issues"]},
    )
    assert codes(r.json()) == ["issues", "pull_request"]
    assert r.json()["title"] == "main"

    r = await client.patch(
        f"/api/subscriptions/{sub['id']}", headers=user.headers, json={"events": ["x"]}
    )
    assert r.status_code == 422


async def test_delete(client, user, link_chat):
    sub = (await subscribe(client, user, await link_chat(user))).json()
    path = f"/api/subscriptions/{sub['id']}"

    assert (await client.delete(path, headers=user.headers)).status_code == 204
    assert (await client.get(path, headers=user.headers)).status_code == 404


async def test_other_users_subscriptions_are_invisible(client, make_user, link_chat):
    alice = await make_user(github_token="a")
    bob = await make_user(github_token="b")
    sub = (await subscribe(client, alice, await link_chat(alice))).json()
    path = f"/api/subscriptions/{sub['id']}"

    assert (await client.get("/api/subscriptions", headers=bob.headers)).json() == []
    assert (await client.get(path, headers=bob.headers)).status_code == 404
    assert (await client.delete(path, headers=bob.headers)).status_code == 404
