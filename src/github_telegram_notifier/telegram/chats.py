import logging

from ..repositories import TelegramChatRepository
from .db import session_maker

logger = logging.getLogger(__name__)


async def unlink_chat(chat_id: int, reason: str) -> None:
    """Removes a chat the bot can no longer write to, with its subscriptions."""
    async with session_maker() as session:
        removed = await TelegramChatRepository(session).delete_by_chat_id(chat_id)
    if removed:
        logger.info("Unlinked chat %s from %s user(s): %s", chat_id, removed, reason)


async def migrate_chat(old_chat_id: int, new_chat_id: int) -> None:
    """A group that becomes a supergroup gets a new chat id."""
    async with session_maker() as session:
        await TelegramChatRepository(session).update_chat_id(old_chat_id, new_chat_id)
    logger.info("Chat %s migrated to %s", old_chat_id, new_chat_id)
