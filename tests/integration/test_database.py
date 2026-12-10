"""Rules enforced by PostgreSQL itself: trigger, procedure, constraints, roles."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from github_telegram_notifier.repositories import (
    GithubRepoRepository,
    SubscribeRepository,
    TelegramChatRepository,
)
from github_telegram_notifier.telegram.db import session_maker as bot_session_maker
from github_telegram_notifier.web.api.db import session_maker as api_session_maker
from github_telegram_notifier.web.webhook_service.db import (
    session_maker as webhook_session_maker,
)

from .conftest import random_chat_id


async def test_trigger_forbids_a_subscription_across_users(make_user, link_chat):
    alice, bob = await make_user(), await make_user()
    alices_chat = await link_chat(alice)
    async with api_session_maker() as session:
        bobs_repo = await GithubRepoRepository(session).create(
            user_id=bob.id, url="https://github.com/bob/repo"
        )
        subs = SubscribeRepository(session)

        with pytest.raises(IntegrityError, match="belong to different users"):
            await subs.create(
                telegram_chat_id=alices_chat,
                github_repository_id=bobs_repo.id,
                title="t",
            )


async def test_trigger_forbids_moving_a_subscription_to_another_users_repo(
    make_user, link_chat
):
    alice, bob = await make_user(), await make_user()
    async with api_session_maker() as session:
        sub = await SubscribeRepository(session).subscribe(
            user_id=alice.id,
            telegram_chat_id=await link_chat(alice),
            repo_url="https://github.com/alice/repo",
            title="t",
            event_codes=["push"],
        )
        bobs_repo = await GithubRepoRepository(session).create(
            user_id=bob.id, url="https://github.com/bob/repo"
        )

        with pytest.raises(IntegrityError, match="belong to different users"):
            await SubscribeRepository(session).update(
                sub, github_repository_id=bobs_repo.id
            )


async def test_procedure_refuses_another_users_chat(make_user, link_chat):
    alice, bob = await make_user(), await make_user()
    bobs_chat = await link_chat(bob)
    async with api_session_maker() as session:
        with pytest.raises(DBAPIError, match="not found"):
            await SubscribeRepository(session).subscribe(
                user_id=alice.id,
                telegram_chat_id=bobs_chat,
                repo_url="https://github.com/alice/repo",
                title="t",
                event_codes=["push"],
            )


@pytest.mark.parametrize(
    ("events", "error"),
    [(["push", "nope"], "Unknown GitHub events: nope"), ([], "At least one event")],
)
async def test_procedure_validates_events(user, link_chat, events, error):
    chat = await link_chat(user)
    async with api_session_maker() as session:
        with pytest.raises(DBAPIError, match=error):
            await SubscribeRepository(session).subscribe(
                user_id=user.id,
                telegram_chat_id=chat,
                repo_url="https://github.com/a/b",
                title="t",
                event_codes=events,
            )


async def test_a_chat_is_linked_to_a_user_once(user):
    chat_id = random_chat_id()
    async with api_session_maker() as session:
        chats = TelegramChatRepository(session)
        await chats.create(user_id=user.id, chat_id=chat_id)
        with pytest.raises(IntegrityError):
            await chats.create(user_id=user.id, chat_id=chat_id)


async def test_a_repository_is_added_by_a_user_once(user):
    async with api_session_maker() as session:
        repos = GithubRepoRepository(session)
        await repos.create(user_id=user.id, url="https://github.com/a/b")
        with pytest.raises(IntegrityError):
            await repos.create(user_id=user.id, url="https://github.com/A/B/")


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT password_hash FROM users",
        "SELECT * FROM chat_link_codes",
        "SELECT * FROM refresh_tokens",
        "DELETE FROM subscriptions",
        "CALL subscribe(1, 1, 'u', 't', ARRAY['push'])",
    ],
)
async def test_webhook_role_only_reads_what_it_needs(statement):
    async with webhook_session_maker() as session:
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.execute(text(statement))


async def test_webhook_role_reads_subscriptions():
    async with webhook_session_maker() as session:
        await session.execute(text("SELECT count(*) FROM subscriptions"))


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM users",
        "INSERT INTO chat_link_codes VALUES ('x', 1, now(), now())",
        "SELECT * FROM subscriptions",
        "SELECT * FROM refresh_tokens",
        "UPDATE telegram_chats SET user_id = 1",
    ],
)
async def test_bot_role_only_touches_link_codes_and_chats(statement):
    async with bot_session_maker() as session:
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.execute(text(statement))
