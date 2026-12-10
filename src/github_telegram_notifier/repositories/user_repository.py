from sqlalchemy import func, select

from ..models import Github_repository, Subscribe, Telegram_chat, User, UserRole
from ..security import hash_password
from .base_repository import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def create(
        self, *, username: str, password: str, role: UserRole = UserRole.USER
    ) -> User:
        password_hash = await hash_password(password)
        return await self.add(
            User(username=username, password_hash=password_hash, role=role)
        )

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(User.username == username)
        return (await self.session.scalars(stmt)).first()

    async def get_all_with_stats(self) -> list[dict]:
        repos_subq = (
            select(
                Github_repository.user_id,
                func.count(Github_repository.id).label("repos_count"),
            )
            .group_by(Github_repository.user_id)
            .subquery()
        )
        chats_subq = (
            select(
                Telegram_chat.user_id,
                func.count(Telegram_chat.id).label("chats_count"),
            )
            .group_by(Telegram_chat.user_id)
            .subquery()
        )
        subs_subq = (
            select(
                Telegram_chat.user_id,
                func.count(Subscribe.id).label("subscriptions_count"),
            )
            .join(Subscribe, Subscribe.telegram_chat_id == Telegram_chat.id)
            .group_by(Telegram_chat.user_id)
            .subquery()
        )

        stmt = (
            select(
                User.id,
                User.username,
                User.role,
                User.github_token_encrypted.is_not(None).label("has_github_token"),
                User.created_at,
                func.coalesce(repos_subq.c.repos_count, 0).label("repositories_count"),
                func.coalesce(chats_subq.c.chats_count, 0).label("chats_count"),
                func.coalesce(subs_subq.c.subscriptions_count, 0).label(
                    "subscriptions_count"
                ),
            )
            .outerjoin(repos_subq, repos_subq.c.user_id == User.id)
            .outerjoin(chats_subq, chats_subq.c.user_id == User.id)
            .outerjoin(subs_subq, subs_subq.c.user_id == User.id)
            .order_by(User.id)
        )
        rows = (await self.session.execute(stmt)).mappings().all()
        return [dict(row) for row in rows]
