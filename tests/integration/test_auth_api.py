import pytest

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
