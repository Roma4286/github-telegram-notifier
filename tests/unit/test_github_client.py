import json
from collections.abc import Callable

import httpx
import pytest

from github_telegram_notifier.config import settings
from github_telegram_notifier.web.webhook_service import github_client
from github_telegram_notifier.web.webhook_service.github_client import (
    GithubError,
    InvalidTokenError,
    check_token,
    create_webhook,
    delete_webhook,
)

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def github(monkeypatch):
    """Routes the client's requests to a handler instead of api.github.com."""
    real_client = httpx.AsyncClient
    requests: list[httpx.Request] = []

    def use(handler: Handler) -> list[httpx.Request]:
        def record(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(
            github_client.httpx,
            "AsyncClient",
            lambda **kw: real_client(transport=httpx.MockTransport(record), **kw),
        )
        return requests

    return use


class TestCreateWebhook:
    async def test_returns_the_new_hook_id(self, github):
        requests = github(lambda r: httpx.Response(201, json={"id": 7}))
        assert await create_webhook("token", "owner/repo", ["push"]) == 7

        sent = requests[0]
        assert sent.url.path == "/repos/owner/repo/hooks"
        assert sent.headers["Authorization"] == "Bearer token"
        config = json.loads(sent.content)["config"]
        assert config["url"] == settings.github_webhook_url
        assert config["secret"] == settings.github_webhook_secret

    async def test_reuses_our_existing_hook(self, github):
        def handler(request):
            if request.method == "POST":
                return httpx.Response(422, json={"message": "Hook already exists"})
            hooks = [
                {"id": 1, "config": {"url": "https://other.example/hook"}},
                {"id": 9, "config": {"url": settings.github_webhook_url}},
            ]
            return httpx.Response(200, json=hooks)

        github(handler)
        assert await create_webhook("token", "owner/repo", ["push"]) == 9

    async def test_422_without_our_hook_is_an_error(self, github):
        def handler(request):
            if request.method == "POST":
                return httpx.Response(422, text='{"message":"Validation Failed"}')
            return httpx.Response(200, json=[])

        github(handler)
        with pytest.raises(GithubError, match="Validation Failed"):
            await create_webhook("token", "owner/repo", ["push"])

    @pytest.mark.parametrize(
        ("status", "error", "message"),
        [
            (401, InvalidTokenError, "invalid"),
            (403, GithubError, "The token is invalid"),
            (404, GithubError, "The token is invalid"),
            (500, GithubError, "GitHub API error 500"),
        ],
    )
    async def test_github_errors(self, github, status, error, message):
        github(lambda r: httpx.Response(status, text="details"))
        with pytest.raises(error, match=message):
            await create_webhook("token", "owner/repo", ["push"])


class TestDeleteWebhook:
    async def test_deletes_the_hook(self, github):
        requests = github(lambda r: httpx.Response(204))
        await delete_webhook("token", "owner/repo", 7)
        assert requests[0].method == "DELETE"
        assert requests[0].url.path == "/repos/owner/repo/hooks/7"

    async def test_an_already_deleted_hook_is_fine(self, github):
        github(lambda r: httpx.Response(404))
        await delete_webhook("token", "owner/repo", 7)

    async def test_other_errors_are_raised(self, github):
        github(lambda r: httpx.Response(500, text="boom"))
        with pytest.raises(GithubError):
            await delete_webhook("token", "owner/repo", 7)


class TestCheckToken:
    @pytest.mark.parametrize(
        "scopes", ["repo", "admin:repo_hook", "read:user, write:repo_hook"]
    )
    async def test_classic_token_with_a_webhook_scope(self, github, scopes):
        github(lambda r: httpx.Response(200, headers={"X-OAuth-Scopes": scopes}))
        await check_token("token")

    @pytest.mark.parametrize("scopes", ["", "read:user, gist"])
    async def test_classic_token_without_a_webhook_scope(self, github, scopes):
        github(lambda r: httpx.Response(200, headers={"X-OAuth-Scopes": scopes}))
        with pytest.raises(InvalidTokenError, match="cannot manage webhooks"):
            await check_token("token")

    async def test_fine_grained_token_has_no_scopes_header(self, github):
        github(lambda r: httpx.Response(200, json={"login": "octocat"}))
        await check_token("token")

    async def test_invalid_token(self, github):
        github(lambda r: httpx.Response(401, json={"message": "Bad credentials"}))
        with pytest.raises(InvalidTokenError, match="invalid"):
            await check_token("token")
