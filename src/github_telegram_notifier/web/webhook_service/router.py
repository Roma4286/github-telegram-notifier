import hashlib
import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from ...config import GITHUB_WEBHOOK_PATH, settings
from ...messaging import Publisher
from ...repositories import GithubRepoRepository, SubscribeRepository
from .db import session_maker
from .formatters import FORMATTERS, fit_message

router = APIRouter(tags=["webhook"])


def get_publisher(request: Request) -> Publisher:
    return request.app.state.publisher


def verify_signature(body: bytes, signature: str | None) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    expected = (
        "sha256="
        + hmac.new(
            settings.github_webhook_secret.encode(), body, hashlib.sha256
        ).hexdigest()
    )
    return hmac.compare_digest(expected, signature)


@router.post(GITHUB_WEBHOOK_PATH)
async def github_webhook(
    request: Request,
    publisher: Annotated[Publisher, Depends(get_publisher)],
    x_github_event: str = Header(),
    x_hub_signature_256: str | None = Header(default=None),
):
    body = await request.body()

    if not verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid signature")

    if x_github_event == "ping":
        return {"status": "pong"}

    formatter = FORMATTERS.get(x_github_event)
    if formatter is None:
        return {"status": "ignored", "reason": "unsupported event"}

    payload = await request.json()
    text = formatter(payload)
    if text is None:
        return {"status": "ignored", "reason": "uninteresting action"}
    text = fit_message(text)

    repo_url = payload["repository"]["html_url"]

    async with session_maker() as session:
        repos = await GithubRepoRepository(session).get_by_url(repo_url)
        subs_repo = SubscribeRepository(session)

        chat_ids: set[int] = set()
        for repo in repos:
            chat_ids.update(
                await subs_repo.get_chat_ids_for_event(
                    github_repository_id=repo.id,
                    event_code=x_github_event,
                )
            )

    if chat_ids:
        try:
            await publisher.publish_many(list(chat_ids), text)
        except Exception as e:
            raise HTTPException(status_code=503, detail="Queue unavailable") from e

    return {"status": "ok", "chats": len(chat_ids)}
