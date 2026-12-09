import httpx

from ...config import settings

API = "https://api.github.com"


class GithubError(Exception):
    pass


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


# Classic tokens need one of these scopes to create repository webhooks
WEBHOOK_SCOPES = {"repo", "admin:repo_hook", "write:repo_hook"}


class InvalidTokenError(GithubError):
    pass


def _raise_for_status(r: httpx.Response) -> None:
    if r.status_code == 401:
        raise InvalidTokenError("GitHub token is invalid, expired or revoked")
    if r.status_code in (403, 404):
        raise GithubError("No access: you need admin rights on the repository")
    if r.is_error:
        raise GithubError(f"GitHub API error {r.status_code}: {r.text}")


async def check_token(token: str) -> None:
    """Checks that the token works and is allowed to manage webhooks.

    Classic tokens report their scopes in X-OAuth-Scopes. Fine-grained
    tokens have no such header: their permissions are per repository,
    so they are checked when a webhook is created.
    """
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{API}/user", headers=_headers(token))
    _raise_for_status(r)
    header = r.headers.get("X-OAuth-Scopes")
    if header is None:
        return
    scopes = {scope.strip() for scope in header.split(",") if scope.strip()}
    if not scopes & WEBHOOK_SCOPES:
        raise InvalidTokenError(
            "GitHub token cannot manage webhooks: it needs the "
            "'admin:repo_hook' or 'repo' scope"
        )


async def create_webhook(token: str, full_name: str, events: list[str]) -> int:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(
            f"{API}/repos/{full_name}/hooks",
            headers=_headers(token),
            json={
                "name": "web",
                "active": True,
                "events": events,
                "config": {
                    "url": settings.github_webhook_url,
                    "content_type": "json",
                    "secret": settings.github_webhook_secret,
                },
            },
        )
        if r.status_code == 422:
            # 422 is returned both when our hook already exists and when
            # the request is invalid, so look for an existing hook first
            hooks = await client.get(
                f"{API}/repos/{full_name}/hooks",
                headers=_headers(token),
                params={"per_page": 100},
            )
            _raise_for_status(hooks)
            for hook in hooks.json():
                if hook["config"].get("url") == settings.github_webhook_url:
                    return hook["id"]
            raise GithubError(f"GitHub rejected the webhook: {r.text}")
        _raise_for_status(r)
        return r.json()["id"]


async def delete_webhook(token: str, full_name: str, hook_id: int) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.delete(
            f"{API}/repos/{full_name}/hooks/{hook_id}", headers=_headers(token)
        )
        if r.status_code == 404:
            return  # already deleted
        _raise_for_status(r)
