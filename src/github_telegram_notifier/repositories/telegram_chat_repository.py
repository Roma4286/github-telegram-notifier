from collections.abc import Sequence

from sqlalchemy import delete, select, update

from ..models import Telegram_chat
from .base_repository import BaseRepository


class TelegramChatRepository(BaseRepository[Telegram_chat]):
    model = Telegram_chat

    async def create(
        self, *, user_id: int, chat_id: int, title: str | None = None
    ) -> Telegram_chat:
        return await self.add(
            Telegram_chat(user_id=user_id, chat_id=chat_id, title=title)
        )

    async def get_by_chat_id(self, chat_id: int) -> Sequence[Telegram_chat]:
        stmt = select(Telegram_chat).where(Telegram_chat.chat_id == chat_id)
        return (await self.session.scalars(stmt)).all()

    async def get_by_user(self, user_id: int) -> Sequence[Telegram_chat]:
        stmt = (
            select(Telegram_chat)
            .where(Telegram_chat.user_id == user_id)
            .order_by(Telegram_chat.id)
        )
        return (await self.session.scalars(stmt)).all()

    async def get_by_user_and_chat_id(
        self, user_id: int, chat_id: int
    ) -> Telegram_chat | None:
        stmt = select(Telegram_chat).where(
            Telegram_chat.user_id == user_id, Telegram_chat.chat_id == chat_id
        )
        return (await self.session.scalars(stmt)).first()

    async def update_chat_id(self, old_chat_id: int, new_chat_id: int) -> None:
        """A group that becomes a supergroup gets a new chat id."""
        await self.session.execute(
            update(Telegram_chat)
            .where(Telegram_chat.chat_id == old_chat_id)
            .values(chat_id=new_chat_id)
        )
        await self.session.commit()

    async def delete_by_chat_id(self, chat_id: int) -> int:
        """Unlinks the chat from every user. Returns how many links were removed."""
        result = await self.session.execute(
            delete(Telegram_chat).where(Telegram_chat.chat_id == chat_id)
        )
        await self.session.commit()
        return result.rowcount
