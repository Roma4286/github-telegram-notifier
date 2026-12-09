from collections.abc import Collection, Sequence

from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from ..github_urls import normalize_repo_url
from ..models import (
    Github_event,
    Subscribe,
    Telegram_chat,
    subscription_events,
)
from .base_repository import BaseRepository

# Subscriptions are always returned with their relations: lazy loading
# does not work with an async session
_WITH_RELATIONS = (
    selectinload(Subscribe.events),
    selectinload(Subscribe.telegram_chat),
    selectinload(Subscribe.github_repository),
)


class SubscribeRepository(BaseRepository[Subscribe]):
    model = Subscribe

    async def get_with_relations(self, id: int) -> Subscribe | None:
        return await self.session.get(
            Subscribe, id, options=_WITH_RELATIONS, populate_existing=True
        )

    async def get_by_user(self, user_id: int) -> Sequence[Subscribe]:
        stmt = (
            select(Subscribe)
            .join(Subscribe.telegram_chat)
            .where(Telegram_chat.user_id == user_id)
            .options(*_WITH_RELATIONS)
            .order_by(Subscribe.id)
        )
        return (await self.session.scalars(stmt)).all()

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

    async def subscribe(
        self,
        *,
        user_id: int,
        telegram_chat_id: int,
        repo_url: str,
        title: str,
        event_codes: Collection[str],
    ) -> Subscribe:
        result = await self.session.execute(
            text(
                "CALL subscribe(:user_id, :telegram_chat_id, :repo_url, :title, :event_codes)"
            ),
            {
                "user_id": user_id,
                "telegram_chat_id": telegram_chat_id,
                "repo_url": normalize_repo_url(repo_url),
                "title": title,
                "event_codes": list(event_codes),
            },
        )
        subscription_id = result.scalar_one()
        await self.session.commit()
        subscription = await self.get_with_relations(subscription_id)
        assert subscription is not None
        return subscription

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
