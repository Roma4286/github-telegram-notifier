import logging
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager

import httpx
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...github_urls import parse_repo_url
from ...models import Github_event, Github_repository, User
from ...repositories import GithubEventRepository, GithubRepoRepository, UserRepository
from ..webhook_service.github_client import (
    GithubError,
    check_token,
    create_webhook,
    delete_webhook,
)

logger = logging.getLogger(__name__)


@contextmanager
def github_errors() -> Iterator[None]:
    try:
        yield
    except GithubError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub is unavailable") from e


async def check_github_token(token: str) -> None:
    with github_errors():
        await check_token(token)


async def get_events(
    session: AsyncSession, codes: Collection[str]
) -> Sequence[Github_event]:
    events = await GithubEventRepository(session).get_by_codes(codes)
    unknown = set(codes) - {event.code for event in events}
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Unknown events: {', '.join(sorted(unknown))}",
        )
    return events


async def add_repository(
    session: AsyncSession, user: User, url: str, title: str | None = None
) -> Github_repository:
    """Creates a webhook on GitHub with the user's token and saves the repository.

    The webhook listens to every supported event: which ones reach a chat
    is decided by its subscriptions.
    """
    token = user.github_token
    if token is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Set a GitHub token first: PUT /api/users/me/github-token",
        )
    events = await GithubEventRepository(session).get_all()
    with github_errors():
        webhook_id = await create_webhook(
            token, parse_repo_url(url), [event.code for event in events]
        )
    try:
        return await GithubRepoRepository(session).create(
            user_id=user.id, url=url, title=title, webhook_id=webhook_id
        )
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Repository is already added"
        ) from e


async def _delete_unused_webhook(
    repos: GithubRepoRepository, token: str, repository: Github_repository
) -> None:
    """Deletes the repository's webhook unless another user tracks it too.

    Best effort: a leftover webhook does no harm, since events without
    subscriptions are dropped.
    """
    if repository.webhook_id is None:
        return
    if len(await repos.get_by_url(repository.url)) > 1:
        return
    try:
        await delete_webhook(
            token, parse_repo_url(repository.url), repository.webhook_id
        )
    except (GithubError, httpx.HTTPError) as e:
        logger.warning(
            "Failed to delete webhook %s of %s: %s",
            repository.webhook_id,
            repository.url,
            e,
        )


async def remove_repository(
    session: AsyncSession, user: User, repository: Github_repository
) -> None:
    """Deletes the repository and, if no other user tracks it, its webhook."""
    repos = GithubRepoRepository(session)
    token = user.github_token
    if token is not None:
        await _delete_unused_webhook(repos, token, repository)
    await repos.delete(repository)


async def remove_github_token(session: AsyncSession, user: User) -> None:
    """Deletes the webhooks created with the user's token, then the token.

    The repositories and subscriptions stay, but without a webhook they get
    no events until the user sets a token again.
    """
    token = user.github_token
    if token is None:
        return
    repos = GithubRepoRepository(session)
    for repository in await repos.get_by_user(user.id):
        await _delete_unused_webhook(repos, token, repository)
        repository.webhook_id = None
    await UserRepository(session).update(user, github_token=None)


async def restore_webhooks(session: AsyncSession, user: User) -> None:
    """Recreates webhooks for the user's repositories that lost theirs.

    Best effort: a repository the token has no admin rights on keeps
    no webhook, and the failure is logged.
    """
    token = user.github_token
    if token is None:
        return
    repos = GithubRepoRepository(session)
    missing = [r for r in await repos.get_by_user(user.id) if r.webhook_id is None]
    if not missing:
        return
    events = [event.code for event in await GithubEventRepository(session).get_all()]
    for repository in missing:
        try:
            repository.webhook_id = await create_webhook(
                token, parse_repo_url(repository.url), events
            )
        except (GithubError, httpx.HTTPError) as e:
            logger.warning("Failed to restore webhook of %s: %s", repository.url, e)
    await session.commit()
