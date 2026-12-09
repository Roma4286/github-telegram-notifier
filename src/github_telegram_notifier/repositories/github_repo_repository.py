from collections.abc import Sequence

from sqlalchemy import select

from ..github_urls import normalize_repo_url
from ..models import Github_repository
from .base_repository import BaseRepository


class GithubRepoRepository(BaseRepository[Github_repository]):
    model = Github_repository

    async def create(
        self,
        *,
        user_id: int,
        url: str,
        title: str | None = None,
        webhook_id: int | None = None,
    ) -> Github_repository:
        return await self.add(
            Github_repository(
                user_id=user_id,
                url=normalize_repo_url(url),
                title=title,
                webhook_id=webhook_id,
            )
        )

    async def get_by_url(self, url: str) -> Sequence[Github_repository]:
        stmt = select(Github_repository).where(
            Github_repository.url == normalize_repo_url(url)
        )
        return (await self.session.scalars(stmt)).all()

    async def get_by_user(self, user_id: int) -> Sequence[Github_repository]:
        stmt = (
            select(Github_repository)
            .where(Github_repository.user_id == user_id)
            .order_by(Github_repository.id)
        )
        return (await self.session.scalars(stmt)).all()

    async def get_by_user_and_url(
        self, user_id: int, url: str
    ) -> Github_repository | None:
        stmt = select(Github_repository).where(
            Github_repository.user_id == user_id,
            Github_repository.url == normalize_repo_url(url),
        )
        return (await self.session.scalars(stmt)).first()
