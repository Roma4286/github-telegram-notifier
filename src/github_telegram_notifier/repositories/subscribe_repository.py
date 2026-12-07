from collections.abc import Sequence

from sqlalchemy import select

from ..models import (
    Github_event,
    Subscribe,
    Telegram_chat,
    subscription_events,
)
from .base_repository import BaseRepository


class SubscribeRepository(BaseRepository[Subscribe]):
    model = Subscribe

    async def create(
        self,
        *,
        telegram_chat_id: int,
        github_repository_id: int,
        title: str,
        events: Sequence[Github_event] = (),
    ) -> Subscribe:
        return await self.add(
            Subscribe(
                telegram_chat_id=telegram_chat_id,
                github_repository_id=github_repository_id,
                title=title,
                events=list(events),
            )
        )

    async def get_by_ids(
        self, *, telegram_chat_id: int, github_repository_id: int
    ) -> Subscribe | None:
        stmt = select(Subscribe).where(
            Subscribe.telegram_chat_id == telegram_chat_id,
            Subscribe.github_repository_id == github_repository_id,
        )
        return (await self.session.scalars(stmt)).first()

    async def get_by_chat(self, *, telegram_chat_id: int) -> Sequence[Subscribe]:
        stmt = select(Subscribe).where(Subscribe.telegram_chat_id == telegram_chat_id)
        return (await self.session.scalars(stmt)).all()

    async def get_by_repository(
        self, *, github_repository_id: int
    ) -> Sequence[Subscribe]:
        stmt = select(Subscribe).where(
            Subscribe.github_repository_id == github_repository_id
        )
        return (await self.session.scalars(stmt)).all()

    async def get_chat_ids_for_event(
        self, *, github_repository_id: int, event_code: str
    ) -> Sequence[int]:
        stmt = (
            select(Telegram_chat.chat_id)
            .join(Subscribe, Subscribe.telegram_chat_id == Telegram_chat.id)
            .join(
                subscription_events,
                subscription_events.c.subscription_id == Subscribe.id,
            )
            .join(Github_event, Github_event.id == subscription_events.c.event_id)
            .where(
                Subscribe.github_repository_id == github_repository_id,
                Github_event.code == event_code,
            )
            .distinct()
        )
        return (await self.session.scalars(stmt)).all()
