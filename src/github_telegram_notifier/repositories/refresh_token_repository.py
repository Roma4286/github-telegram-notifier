import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, update

from ..models import Refresh_token
from .base_repository import BaseRepository


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _split(token: str) -> tuple[uuid.UUID, str] | None:
    session_id, _, secret = token.partition(".")
    if not secret:
        return None
    try:
        return uuid.UUID(hex=session_id), secret
    except ValueError:
        return None


class RefreshTokenRepository(BaseRepository[Refresh_token]):
    """Login sessions. A refresh token is "<session id>.<secret>"."""

    model = Refresh_token

    async def create(self, *, user_id: int, ttl: timedelta) -> str:
        await self.session.execute(
            delete(Refresh_token).where(Refresh_token.expires_at <= func.now())
        )
        session_id, secret = uuid.uuid4(), secrets.token_urlsafe(32)
        self.session.add(
            Refresh_token(
                id=session_id,
                user_id=user_id,
                token_hash=_hash(secret),
                expires_at=func.now() + ttl,
            )
        )
        await self.session.commit()
        return f"{session_id.hex}.{secret}"

    async def rotate(self, token: str, *, ttl: timedelta) -> tuple[int, str] | None:
        """Replaces a valid refresh token with a new one.

        Returns the user id and the new token. A token that was already
        replaced means it leaked: the whole session is closed.
        """
        parts = _split(token)
        if parts is None:
            return None
        session_id, secret = parts
        new_secret = secrets.token_urlsafe(32)
        # a single statement, so a token can be used only once
        stmt = (
            update(Refresh_token)
            .where(
                Refresh_token.id == session_id,
                Refresh_token.token_hash == _hash(secret),
                Refresh_token.expires_at > func.now(),
            )
            .values(token_hash=_hash(new_secret), expires_at=func.now() + ttl)
            .returning(Refresh_token.user_id)
        )
        user_id = (await self.session.execute(stmt)).scalar_one_or_none()
        if user_id is None:
            await self.session.execute(
                delete(Refresh_token).where(Refresh_token.id == session_id)
            )
            await self.session.commit()
            return None
        await self.session.commit()
        return user_id, f"{session_id.hex}.{new_secret}"

    async def revoke(self, token: str) -> None:
        parts = _split(token)
        if parts is None:
            return
        session_id, secret = parts
        await self.session.execute(
            delete(Refresh_token).where(
                Refresh_token.id == session_id,
                Refresh_token.token_hash == _hash(secret),
            )
        )
        await self.session.commit()

    async def revoke_all(self, user_id: int) -> None:
        await self.session.execute(
            delete(Refresh_token).where(Refresh_token.user_id == user_id)
        )
        await self.session.commit()
