from .conftest import BAD_TOKEN


async def me(client, user) -> dict:
    return (await client.get("/api/users/me", headers=user.headers)).json()


async def webhooks(client, user) -> dict[str, int | None]:
    r = await client.get("/api/repositories", headers=user.headers)
    return {repo["url"]: repo["webhook_id"] for repo in r.json()}


async def add_repo(client, user, name: str) -> None:
    r = await client.post(
        "/api/repositories",
        headers=user.headers,
        json={"url": f"https://github.com/{name}"},
    )
    assert r.status_code == 201, r.text


async def test_a_valid_token_is_saved(client, make_user):
    user = await make_user()
    r = await client.put(
        "/api/users/me/github-token", headers=user.headers, json={"token": "good"}
    )
    assert r.status_code == 204
    assert (await me(client, user))["has_github_token"] is True


async def test_a_bad_token_is_rejected_and_not_saved(client, make_user):
    user = await make_user()
    r = await client.put(
        "/api/users/me/github-token", headers=user.headers, json={"token": BAD_TOKEN}
    )
    assert r.status_code == 400
    assert "invalid" in r.json()["detail"]
    assert (await me(client, user))["has_github_token"] is False


async def test_deleting_the_token_deletes_its_webhooks(client, user, github):
    await add_repo(client, user, "owner/one")
    await add_repo(client, user, "owner/two")
    hooks = await webhooks(client, user)

    github.calls.clear()
    r = await client.delete("/api/users/me/github-token", headers=user.headers)

    assert r.status_code == 204
    assert sorted(github.calls) == [
        ("delete", "owner/one", hooks["https://github.com/owner/one"]),
        ("delete", "owner/two", hooks["https://github.com/owner/two"]),
    ]
    assert set((await webhooks(client, user)).values()) == {None}
    assert (await me(client, user))["has_github_token"] is False


async def test_a_webhook_shared_with_another_user_is_kept(client, make_user, github):
    alice = await make_user(github_token="alice-token")
    bob = await make_user(github_token="bob-token")
    await add_repo(client, alice, "owner/shared")
    await add_repo(client, bob, "owner/shared")

    github.calls.clear()
    await client.delete("/api/users/me/github-token", headers=alice.headers)

    assert github.calls == []
    assert list((await webhooks(client, bob)).values()) != [None]


async def test_a_failing_webhook_does_not_block_deleting_the_token(
    client, user, github
):
    await add_repo(client, user, "owner/revoked")
    github.failing.add("owner/revoked")

    r = await client.delete("/api/users/me/github-token", headers=user.headers)

    assert r.status_code == 204
    assert (await me(client, user))["has_github_token"] is False


async def test_a_new_token_restores_the_webhooks(client, user, github):
    await add_repo(client, user, "owner/one")
    await add_repo(client, user, "owner/no-admin")
    await client.delete("/api/users/me/github-token", headers=user.headers)
    github.failing.add("owner/no-admin")

    r = await client.put(
        "/api/users/me/github-token", headers=user.headers, json={"token": "new"}
    )

    assert r.status_code == 204
    hooks = await webhooks(client, user)
    assert hooks["https://github.com/owner/one"] is not None
    # without admin rights the repository stays without a webhook
    assert hooks["https://github.com/owner/no-admin"] is None
