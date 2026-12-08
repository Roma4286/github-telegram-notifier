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


def parse_repo_url(url: str) -> str:
    """https://github.com/owner/repo -> owner/repo"""
    return url.rstrip("/").removesuffix(".git").split("github.com/")[1]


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
                    "url": settings.public_webhook_url,
                    "content_type": "json",
                    "secret": settings.github_webhook_secret,
                },
            },
        )
        if r.status_code == 422:
            hooks = await client.get(
                f"{API}/repos/{full_name}/hooks", headers=_headers(token)
            )
            for hook in hooks.json():
                if hook["config"].get("url") == settings.public_webhook_url:
                    return hook["id"]
        if r.status_code in (401, 403, 404):
            raise GithubError(
                "No access: check the token and that you have admin rights on the repo"
            )
        r.raise_for_status()
        return r.json()["id"]


async def delete_webhook(token: str, full_name: str, hook_id: int) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.delete(
            f"{API}/repos/{full_name}/hooks/{hook_id}", headers=_headers(token)
        )
        if r.status_code not in (204, 404):
            r.raise_for_status()
