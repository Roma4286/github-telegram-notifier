from collections.abc import Collection, Sequence

from sqlalchemy import select

from ..models import Github_event
from .base_repository import BaseRepository


class GithubEventRepository(BaseRepository[Github_event]):
    model = Github_event

    async def get_by_code(self, code: str) -> Github_event | None:
        stmt = select(Github_event).where(Github_event.code == code)
        return (await self.session.scalars(stmt)).first()

    async def get_by_codes(self, codes: Collection[str]) -> Sequence[Github_event]:
        stmt = select(Github_event).where(Github_event.code.in_(codes))
        return (await self.session.scalars(stmt)).all()
