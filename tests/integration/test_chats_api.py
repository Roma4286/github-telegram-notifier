from datetime import datetime

from github_telegram_notifier.config import settings


async def test_link_gives_one_time_bot_links(client, user):
    r = await client.post("/api/chats/link", headers=user.headers)

    assert r.status_code == 201
    link = r.json()
    bot = f"https://t.me/{settings.telegram_bot_username}"
    assert link["private_chat_url"] == f"{bot}?start={link['code']}"
    assert link["group_chat_url"] == f"{bot}?startgroup={link['code']}"
    assert link["command"].endswith(link["code"])
    assert datetime.fromisoformat(link["expires_at"])


async def test_every_link_has_its_own_code(client, user):
    first = await client.post("/api/chats/link", headers=user.headers)
    second = await client.post("/api/chats/link", headers=user.headers)
    assert first.json()["code"] != second.json()["code"]


async def test_link_needs_authentication(client):
    assert (await client.post("/api/chats/link")).status_code == 401


async def test_chats_cannot_be_added_by_id(client, user):
    r = await client.post("/api/chats", headers=user.headers, json={"chat_id": 1})
    assert r.status_code == 405


async def test_list_update_and_delete_own_chat(client, user, link_chat):
    chat_id = await link_chat(user, title="team")

    r = await client.get("/api/chats", headers=user.headers)
    assert [chat["id"] for chat in r.json()] == [chat_id]

    r = await client.patch(
        f"/api/chats/{chat_id}", headers=user.headers, json={"title": "renamed"}
    )
    assert r.status_code == 200
    assert r.json()["title"] == "renamed"

    r = await client.delete(f"/api/chats/{chat_id}", headers=user.headers)
    assert r.status_code == 204
    r = await client.get(f"/api/chats/{chat_id}", headers=user.headers)
    assert r.status_code == 404


async def test_other_users_chats_are_invisible(client, make_user, link_chat):
    alice, bob = await make_user(), await make_user()
    chat_id = await link_chat(alice)

    assert (await client.get("/api/chats", headers=bob.headers)).json() == []
    for method in ("get", "delete"):
        r = await client.request(method, f"/api/chats/{chat_id}", headers=bob.headers)
        assert r.status_code == 404
    r = await client.patch(
        f"/api/chats/{chat_id}", headers=bob.headers, json={"title": "x"}
    )
    assert r.status_code == 404
