from datetime import datetime, timedelta

import pytest
from aiogram.filters import CommandObject
from aiogram.types import (
    Chat,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    Message,
)
from aiogram.types import User as TelegramUser

from github_telegram_notifier.repositories import (
    ChatLinkCodeRepository,
    TelegramChatRepository,
)
from github_telegram_notifier.telegram import bot
from github_telegram_notifier.web.api.db import session_maker

from .conftest import random_chat_id

SENDER = TelegramUser(id=1, is_bot=False, first_name="Alice")
BOT = TelegramUser(id=2, is_bot=True, first_name="Bot")


class Telegram:
    """Feeds updates to the bot's handlers and records its answers."""

    def __init__(self, monkeypatch):
        self.answers: list[str] = []
        self.is_admin = True

        async def answer(message, text, **kwargs):
            self.answers.append(text)

        async def is_group_admin(message):
            return self.is_admin

        monkeypatch.setattr(Message, "answer", answer)
        monkeypatch.setattr(bot, "is_group_admin", is_group_admin)

    async def start(self, chat: Chat, code: str) -> str:
        message = Message(
            message_id=1,
            date=datetime.now(),
            chat=chat,
            from_user=SENDER,
            text=f"/start {code}",
        )
        command = CommandObject(prefix="/", command="start", args=code)
        await bot.link_chat(message, command)
        return self.answers[-1]


@pytest.fixture
def telegram(monkeypatch) -> Telegram:
    return Telegram(monkeypatch)


def private_chat(chat_id: int) -> Chat:
    return Chat(id=chat_id, type="private", first_name="Alice")


def group_chat(chat_id: int, title: str = "Team") -> Chat:
    return Chat(id=chat_id, type="supergroup", title=title)


async def new_code(user, ttl=timedelta(minutes=5)) -> str:
    async with session_maker() as session:
        link = await ChatLinkCodeRepository(session).create(user_id=user.id, ttl=ttl)
        return link.code


async def chats_of(user) -> list[tuple[int, str | None]]:
    async with session_maker() as session:
        chats = await TelegramChatRepository(session).get_by_user(user.id)
        return [(chat.chat_id, chat.title) for chat in chats]


async def test_start_with_a_code_links_a_private_chat(telegram, user):
    chat_id = random_chat_id()

    answer = await telegram.start(private_chat(chat_id), await new_code(user))

    assert answer.startswith("Chat linked")
    assert await chats_of(user) == [(chat_id, "Alice")]


async def test_a_code_works_only_once(telegram, user):
    code = await new_code(user)
    await telegram.start(private_chat(random_chat_id()), code)

    answer = await telegram.start(private_chat(random_chat_id()), code)

    assert "invalid or has expired" in answer
    assert len(await chats_of(user)) == 1


@pytest.mark.parametrize("code", ["unknown-code", ""])
async def test_unknown_codes_are_rejected(telegram, user, code):
    answer = await telegram.start(private_chat(random_chat_id()), code)
    assert "invalid or has expired" in answer
    assert await chats_of(user) == []


async def test_expired_codes_are_rejected(telegram, user):
    code = await new_code(user, ttl=timedelta(seconds=-1))
    answer = await telegram.start(private_chat(random_chat_id()), code)
    assert "invalid or has expired" in answer


async def test_group_admin_links_a_group(telegram, user):
    chat_id = random_chat_id()
    await telegram.start(group_chat(chat_id), await new_code(user))
    assert await chats_of(user) == [(chat_id, "Team")]


async def test_only_a_group_admin_can_link_it(telegram, user):
    telegram.is_admin = False
    code = await new_code(user)

    answer = await telegram.start(group_chat(random_chat_id()), code)

    assert "administrator" in answer
    assert await chats_of(user) == []
    # the code was not spent: an admin can still use it
    telegram.is_admin = True
    assert (await telegram.start(group_chat(random_chat_id()), code)).startswith(
        "Chat linked"
    )


async def test_relinking_a_chat_updates_it_instead_of_duplicating(telegram, user):
    chat_id = random_chat_id()
    await telegram.start(group_chat(chat_id, "Old"), await new_code(user))
    await telegram.start(group_chat(chat_id, "New"), await new_code(user))
    assert await chats_of(user) == [(chat_id, "New")]


async def test_removing_the_bot_unlinks_the_chat(user, link_chat):
    kept, removed = random_chat_id(), random_chat_id()
    await link_chat(user, kept)
    await link_chat(user, removed)

    def update(chat_id, new_member):
        return ChatMemberUpdated(
            chat=group_chat(chat_id),
            from_user=SENDER,
            date=datetime.now(),
            old_chat_member=ChatMemberMember(user=BOT),
            new_chat_member=new_member,
        )

    await bot.bot_membership_changed(update(kept, ChatMemberMember(user=BOT)))
    await bot.bot_membership_changed(update(removed, ChatMemberLeft(user=BOT)))

    assert [chat_id for chat_id, _ in await chats_of(user)] == [kept]


async def test_group_migration_moves_the_chat_id(user, link_chat):
    old, new = random_chat_id(), random_chat_id()
    await link_chat(user, old, title="Team")
    message = Message(
        message_id=2,
        date=datetime.now(),
        chat=Chat(id=old, type="group", title="Team"),
        migrate_to_chat_id=new,
    )

    await bot.group_migrated(message)

    assert await chats_of(user) == [(new, "Team")]
