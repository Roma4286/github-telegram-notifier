async def create(client, user, url: str, **extra):
    return await client.post(
        "/api/repositories", headers=user.headers, json={"url": url, **extra}
    )


async def test_create_normalizes_the_url_and_creates_a_webhook(client, user, github):
    r = await create(client, user, "https://github.com/Owner/Repo.git/", title="main")

    assert r.status_code == 201
    repo = r.json()
    assert repo["url"] == "https://github.com/owner/repo"
    assert repo["title"] == "main"
    assert repo["webhook_id"] is not None
    assert github.calls == [("create", "owner/repo")]


async def test_create_needs_a_github_token(client, make_user, github):
    user = await make_user()
    r = await create(client, user, "https://github.com/owner/repo")
    assert r.status_code == 400
    assert "GitHub token" in r.json()["detail"]
    assert github.calls == []


async def test_create_rejects_a_non_repository_url(client, user):
    r = await create(client, user, "https://gitlab.com/owner/repo")
    assert r.status_code == 422


async def test_the_same_repository_cannot_be_added_twice(client, user):
    await create(client, user, "https://github.com/owner/repo")
    r = await create(client, user, "https://github.com/OWNER/repo/")
    assert r.status_code == 409


async def test_github_refusal_is_reported(client, user, github):
    github.failing.add("owner/private")
    r = await create(client, user, "https://github.com/owner/private")
    assert r.status_code == 400
    assert "admin rights" in r.json()["detail"]
    assert (await client.get("/api/repositories", headers=user.headers)).json() == []


async def test_update_and_delete(client, user, github):
    repo = (await create(client, user, "https://github.com/owner/repo")).json()

    r = await client.patch(
        f"/api/repositories/{repo['id']}", headers=user.headers, json={"title": "x"}
    )
    assert r.json()["title"] == "x"

    r = await client.delete(f"/api/repositories/{repo['id']}", headers=user.headers)
    assert r.status_code == 204
    assert ("delete", "owner/repo", repo["webhook_id"]) in github.calls


async def test_deleting_a_shared_repository_keeps_the_webhook(
    client, make_user, github
):
    alice = await make_user(github_token="a")
    bob = await make_user(github_token="b")
    repo = (await create(client, alice, "https://github.com/owner/shared")).json()
    await create(client, bob, "https://github.com/owner/shared")

    github.calls.clear()
    await client.delete(f"/api/repositories/{repo['id']}", headers=alice.headers)

    assert github.calls == []


async def test_other_users_repositories_are_invisible(client, make_user):
    alice = await make_user(github_token="a")
    bob = await make_user(github_token="b")
    repo = (await create(client, alice, "https://github.com/owner/repo")).json()

    assert (await client.get("/api/repositories", headers=bob.headers)).json() == []
    path = f"/api/repositories/{repo['id']}"
    assert (await client.get(path, headers=bob.headers)).status_code == 404
    assert (await client.delete(path, headers=bob.headers)).status_code == 404
