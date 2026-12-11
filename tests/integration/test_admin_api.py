from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import update

from github_telegram_notifier.messaging import FAILED_QUEUE
from github_telegram_notifier.models import User, UserRole
from github_telegram_notifier.web.api.routers.admin import router as admin_module

from .test_subscriptions_api import subscribe

ADMIN_API = "/api/admin"
FAILED_URL = f"{ADMIN_API}/notifications/failed"


@pytest.fixture
async def admin(make_user, admin_session):
    user = await make_user()
    await admin_session.execute(
        update(User).where(User.id == user.id).values(role=UserRole.ADMIN)
    )
    await admin_session.commit()
    return user


@pytest.fixture
def failed_queue(monkeypatch):
    queue = SimpleNamespace(get=AsyncMock(), purge=AsyncMock())
    channel = SimpleNamespace(
        declare_queue=AsyncMock(),
        get_queue=AsyncMock(return_value=queue),
    )
    context = MagicMock()
    context.__aenter__.return_value = channel
    connection = SimpleNamespace(
        channel=MagicMock(return_value=context), close=AsyncMock()
    )
    connect = AsyncMock(return_value=connection)
    monkeypatch.setattr(admin_module.aio_pika, "connect_robust", connect)
    return SimpleNamespace(
        queue=queue, channel=channel, connection=connection, connect=connect
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/users"),
        ("DELETE", "/users/{user_id}"),
        ("GET", "/stats"),
        ("GET", "/notifications/failed"),
        ("DELETE", "/notifications/failed"),
    ],
)
async def test_admin_routes_require_admin(
    client, user, admin, failed_queue, method, path
):
    url = f"{ADMIN_API}{path.format(user_id=admin.id)}"

    anonymous = await client.request(method, url)
    regular = await client.request(method, url, headers=user.headers)

    assert anonymous.status_code == 401
    assert regular.status_code == 403
    failed_queue.connect.assert_not_awaited()


async def test_admin_lists_users_with_resource_counts(client, admin, user, link_chat):
    created = await subscribe(client, user, await link_chat(user))
    assert created.status_code == 200, created.text

    response = await client.get(f"{ADMIN_API}/users", headers=admin.headers)

    assert response.status_code == 200
    users = {item["id"]: item for item in response.json()}
    assert users[admin.id]["role"] == "admin"
    assert users[admin.id]["has_github_token"] is False
    item = users[user.id]
    assert datetime.fromisoformat(item["created_at"])
    assert {key: value for key, value in item.items() if key != "created_at"} == {
        "id": user.id,
        "username": user.username,
        "role": "user",
        "has_github_token": True,
        "repositories_count": 1,
        "chats_count": 1,
        "subscriptions_count": 1,
    }


async def test_admin_stats_count_new_resources(client, admin, make_user, link_chat):
    before = await client.get(f"{ADMIN_API}/stats", headers=admin.headers)
    assert before.status_code == 200
    user = await make_user(github_token="good-token")
    created = await subscribe(client, user, await link_chat(user))
    assert created.status_code == 200, created.text

    after = await client.get(f"{ADMIN_API}/stats", headers=admin.headers)

    assert after.status_code == 200
    assert after.json() == {
        key: before.json()[key] + 1
        for key in (
            "users_count",
            "repositories_count",
            "chats_count",
            "subscriptions_count",
        )
    }


async def test_admin_deletes_another_user(client, admin, user):
    url = f"{ADMIN_API}/users/{user.id}"

    deleted = await client.delete(url, headers=admin.headers)
    missing = await client.delete(url, headers=admin.headers)

    assert deleted.status_code == 204
    assert missing.status_code == 404
    profile = await client.get("/api/users/me", headers=user.headers)
    assert profile.status_code == 401


async def test_admin_cannot_delete_own_account(client, admin):
    response = await client.delete(
        f"{ADMIN_API}/users/{admin.id}", headers=admin.headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete your own admin account"
    profile = await client.get("/api/users/me", headers=admin.headers)
    assert profile.status_code == 200


async def test_admin_previews_failed_notifications_without_consuming_them(
    client, admin, failed_queue
):
    first = SimpleNamespace(
        body=b'{"chat_id": 42, "text": "message"}',
        headers={"attempts": "3"},
        delivery_tag=10,
        redelivered=False,
        content_type="application/json",
        nack=AsyncMock(),
    )
    second = SimpleNamespace(
        body=b"invalid JSON",
        headers={"attempts": "unknown"},
        delivery_tag=11,
        redelivered=True,
        content_type=None,
        nack=AsyncMock(),
    )
    failed_queue.queue.get.side_effect = [first, second]

    response = await client.get(FAILED_URL, headers=admin.headers, params={"limit": 2})

    assert response.status_code == 200
    assert response.json() == {
        "queue": FAILED_QUEUE,
        "count": 2,
        "items": [
            {
                "delivery_tag": 10,
                "redelivered": False,
                "attempts": 3,
                "content_type": "application/json",
                "payload": {"chat_id": 42, "text": "message"},
            },
            {
                "delivery_tag": 11,
                "redelivered": True,
                "attempts": None,
                "content_type": None,
                "payload": "invalid JSON",
            },
        ],
    }
    failed_queue.channel.get_queue.assert_awaited_once_with(FAILED_QUEUE, ensure=True)
    assert failed_queue.queue.get.await_count == 2
    first.nack.assert_awaited_once_with(requeue=True)
    second.nack.assert_awaited_once_with(requeue=True)
    failed_queue.connection.close.assert_awaited_once()


async def test_admin_previews_empty_failed_queue(client, admin, failed_queue):
    failed_queue.queue.get.return_value = None

    response = await client.get(FAILED_URL, headers=admin.headers)

    assert response.status_code == 200
    assert response.json() == {"queue": FAILED_QUEUE, "count": 0, "items": []}
    failed_queue.queue.get.assert_awaited_once_with(no_ack=False, fail=False)


@pytest.mark.parametrize("limit", [0, 501])
async def test_admin_rejects_queue_preview_limits_out_of_range(
    client, admin, failed_queue, limit
):
    response = await client.get(
        FAILED_URL, headers=admin.headers, params={"limit": limit}
    )

    assert response.status_code == 422
    failed_queue.connect.assert_not_awaited()


@pytest.mark.parametrize("purge_result", [3, SimpleNamespace(message_count=3)])
async def test_admin_purges_failed_queue(client, admin, failed_queue, purge_result):
    failed_queue.queue.purge.return_value = purge_result

    response = await client.delete(FAILED_URL, headers=admin.headers)

    assert response.status_code == 200
    assert response.json() == {"queue": FAILED_QUEUE, "purged_count": 3}
    failed_queue.channel.get_queue.assert_awaited_once_with(FAILED_QUEUE, ensure=True)
    failed_queue.queue.purge.assert_awaited_once_with()
    failed_queue.connection.close.assert_awaited_once()
