import secrets
from datetime import timedelta

from sqlalchemy import delete, func

from ..models import Chat_link_code
from .base_repository import BaseRepository


class ChatLinkCodeRepository(BaseRepository[Chat_link_code]):
    model = Chat_link_code

    async def create(self, *, user_id: int, ttl: timedelta) -> Chat_link_code:
        # expired codes are useless: clean them up on the way
        await self.session.execute(
            delete(Chat_link_code).where(Chat_link_code.expires_at <= func.now())
        )
        # times are taken from the database clock, as everywhere else
        return await self.add(
            Chat_link_code(
                code=secrets.token_urlsafe(16),
                user_id=user_id,
                expires_at=func.now() + ttl,
            )
        )

    async def consume(self, code: str) -> int | None:
        """Deletes a valid code and returns its user id.

        A single statement, so a code can be used only once even if two
        messages with it arrive at the same time. The caller commits.
        """
        stmt = (
            delete(Chat_link_code)
            .where(Chat_link_code.code == code, Chat_link_code.expires_at > func.now())
            .returning(Chat_link_code.user_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()
