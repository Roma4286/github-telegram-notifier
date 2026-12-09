import asyncio
import logging

from aiogram import Dispatcher, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import ChatMemberUpdated, Message
from sqlalchemy.exc import IntegrityError

from ..database import check_db_connection
from ..repositories import ChatLinkCodeRepository, TelegramChatRepository
from .chats import migrate_chat, unlink_chat
from .client import bot
from .db import engine, session_maker
from .worker import run_worker

logger = logging.getLogger(__name__)

router = Router()

GROUP_TYPES = {ChatType.GROUP, ChatType.SUPERGROUP}
ADMIN_STATUSES = {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}
GONE_STATUSES = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}


async def is_group_admin(message: Message) -> bool:
    if message.from_user is None:
        return False
    member = await message.chat.get_member(message.from_user.id)
    return member.status in ADMIN_STATUSES


# must come before the plain /start handler, which would match it too
@router.message(CommandStart(deep_link=True))
async def link_chat(message: Message, command: CommandObject):
    """/start <code>: links this chat to the user who issued the code."""
    chat = message.chat
    if chat.type in GROUP_TYPES and not await is_group_admin(message):
        await message.answer("Only a group administrator can link this group.")
        return

    code = command.args or ""
    title = chat.title or chat.full_name
    async with session_maker() as session:
        user_id = await ChatLinkCodeRepository(session).consume(code)
        if user_id is None:
            await message.answer(
                "This link is invalid or has expired. Get a new one in the API: "
                "POST /api/chats/link"
            )
            return
        chats = TelegramChatRepository(session)
        existing = await chats.get_by_user_and_chat_id(user_id, chat.id)
        try:
            if existing is None:
                await chats.create(user_id=user_id, chat_id=chat.id, title=title)
            else:
                await chats.update(existing, title=title)
        except IntegrityError:
            # linked by another code of the same user at the same moment
            await session.rollback()

    logger.info("Linked chat %s to user %s", chat.id, user_id)
    await message.answer(
        "Chat linked. Now subscribe it to repositories in the API: "
        "its id is in GET /api/chats"
    )


@router.message(CommandStart())
async def start(message: Message):
    if message.from_user is None:
        return
    logger.info("/start from user %s", message.from_user.id)
    await message.answer(f"Your id: {message.from_user.id}")


@router.message(F.migrate_to_chat_id)
async def group_migrated(message: Message):
    assert message.migrate_to_chat_id is not None
    await migrate_chat(message.chat.id, message.migrate_to_chat_id)


@router.my_chat_member()
async def bot_membership_changed(update: ChatMemberUpdated):
    """The bot was removed from a group or blocked in a private chat."""
    if update.new_chat_member.status in GONE_STATUSES:
        await unlink_chat(update.chat.id, f"bot is {update.new_chat_member.status}")


async def main():
    await check_db_connection(engine)
    dp = Dispatcher()
    dp.include_router(router)
    try:
        await asyncio.gather(
            dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types()),
            run_worker(),
        )
    finally:
        await engine.dispose()
