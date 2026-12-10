import pytest
from sqlalchemy import text

from .conftest import USER_PREFIX


async def test_register_login_and_me(client):
    username = f"{USER_PREFIX}alice"
    r = await client.post(
        "/api/auth/register", json={"username": username, "password": "password123"}
    )
    assert r.status_code == 201
    assert r.json()["username"] == username
    assert r.json()["role"] == "user"
    assert r.json()["has_github_token"] is False
    assert "password" not in r.text

    r = await client.post(
        "/api/auth/token", data={"username": username, "password": "password123"}
    )
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = await client.get("/api/users/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["username"] == username


async def test_username_is_unique(client, user):
    r = await client.post(
        "/api/auth/register",
        json={"username": user.username, "password": "password123"},
    )
    assert r.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"username": f"{USER_PREFIX}bob", "password": "short"},
        {"username": "ab", "password": "password123"},
        {"username": "has space", "password": "password123"},
        {"username": f"{USER_PREFIX}bob"},
    ],
)
async def test_register_validation(client, body):
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 422


@pytest.mark.parametrize("password", ["wrong-password", ""])
async def test_login_with_a_wrong_password(client, user, password):
    r = await client.post(
        "/api/auth/token", data={"username": user.username, "password": password}
    )
    assert r.status_code in (401, 422)


async def test_login_of_an_unknown_user(client):
    r = await client.post(
        "/api/auth/token",
        data={"username": f"{USER_PREFIX}nobody", "password": "password123"},
    )
    assert r.status_code == 401


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer junk"}, {"Authorization": "Basic x"}]
)
async def test_protected_endpoints_need_a_valid_token(client, headers):
    r = await client.get("/api/users/me", headers=headers)
    assert r.status_code == 401


async def login(client, username: str) -> dict:
    r = await client.post(
        "/api/auth/token", data={"username": username, "password": "password123"}
    )
    assert r.status_code == 200
    return r.json()


def bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def refresh(client, tokens: dict):
    return await client.post(
        "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )


async def test_refresh_returns_a_new_pair(client, user):
    tokens = await login(client, user.username)

    r = await refresh(client, tokens)
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    r = await client.get("/api/users/me", headers=bearer(new))
    assert r.status_code == 200
    assert r.json()["id"] == user.id


async def test_a_reused_refresh_token_closes_the_session(client, user):
    tokens = await login(client, user.username)
    new = (await refresh(client, tokens)).json()

    r = await refresh(client, tokens)
    assert r.status_code == 401
    # whoever got the new token is logged out as well
    r = await refresh(client, new)
    assert r.status_code == 401


async def test_logout_closes_only_its_session(client, user):
    first = await login(client, user.username)
    second = await login(client, user.username)

    r = await client.post(
        "/api/auth/logout", json={"refresh_token": first["refresh_token"]}
    )
    assert r.status_code == 204

    assert (await refresh(client, first)).status_code == 401
    assert (await refresh(client, second)).status_code == 200


async def test_logout_all_closes_every_session(client, user):
    first = await login(client, user.username)
    second = await login(client, user.username)

    r = await client.post("/api/auth/logout-all", headers=bearer(first))
    assert r.status_code == 204

    assert (await refresh(client, first)).status_code == 401
    assert (await refresh(client, second)).status_code == 401


async def test_logout_all_needs_an_access_token(client):
    r = await client.post("/api/auth/logout-all")
    assert r.status_code == 401


async def test_an_expired_refresh_token_is_rejected(client, user, admin_session):
    tokens = await login(client, user.username)
    await admin_session.execute(
        text(
            "UPDATE refresh_tokens SET expires_at = now() - interval '1 second' "
            "WHERE user_id = :user_id"
        ),
        {"user_id": user.id},
    )
    await admin_session.commit()

    assert (await refresh(client, tokens)).status_code == 401


@pytest.mark.parametrize(
    "token", ["", "junk", "junk.", ".junk", "a.b.c", f"{'f' * 33}.secret"]
)
async def test_a_malformed_refresh_token_is_rejected(client, token):
    r = await client.post("/api/auth/refresh", json={"refresh_token": token})
    assert r.status_code == 401
    r = await client.post("/api/auth/logout", json={"refresh_token": token})
    assert r.status_code == 204


async def test_logout_needs_the_secret_of_the_session(client, user):
    victim = await login(client, user.username)
    session_id = victim["refresh_token"].split(".", 1)[0]

    r = await client.post(
        "/api/auth/logout", json={"refresh_token": f"{session_id}.guess"}
    )
    assert r.status_code == 204
    assert (await refresh(client, victim)).status_code == 200


async def test_sessions_are_deleted_with_the_user(client, user, admin_session):
    await login(client, user.username)
    await admin_session.execute(
        text("DELETE FROM users WHERE id = :id"), {"id": user.id}
    )
    await admin_session.commit()
    count = await admin_session.scalar(
        text("SELECT count(*) FROM refresh_tokens WHERE user_id = :id"),
        {"id": user.id},
    )
    assert count == 0
