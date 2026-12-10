from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    Enum,
    ForeignKey,
    Table,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .security import decrypt_secret, encrypt_secret, verify_password


class Base(DeclarativeBase):
    pass


class UserRole(enum.Enum):
    USER = "user"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str] = mapped_column()
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.USER)
    github_token_encrypted: Mapped[str | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    telegram_chats: Mapped[list[Telegram_chat]] = relationship(
        "Telegram_chat",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    github_repositories: Mapped[list[Github_repository]] = relationship(
        "Github_repository",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    async def check_password(self, password: str) -> bool:
        return await verify_password(password, self.password_hash)

    @property
    def has_github_token(self) -> bool:
        return self.github_token_encrypted is not None

    @property
    def github_token(self) -> str | None:
        if self.github_token_encrypted is None:
            return None
        return decrypt_secret(self.github_token_encrypted)

    @github_token.setter
    def github_token(self, value: str | None) -> None:
        self.github_token_encrypted = None if value is None else encrypt_secret(value)


class Telegram_chat(Base):
    __tablename__ = "telegram_chats"
    __table_args__ = (
        UniqueConstraint("user_id", "chat_id", name="uq_telegram_chats_user_chat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    title: Mapped[str | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    user: Mapped[User] = relationship("User", back_populates="telegram_chats")
    subscriptions: Mapped[list[Subscribe]] = relationship(
        "Subscribe",
        back_populates="telegram_chat",
        cascade="all, delete-orphan",
    )


class Github_repository(Base):
    __tablename__ = "github_repositories"
    __table_args__ = (
        UniqueConstraint("user_id", "url", name="uq_github_repositories_user_url"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str | None] = mapped_column()
    url: Mapped[str] = mapped_column()
    webhook_id: Mapped[int | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    user: Mapped[User] = relationship("User", back_populates="github_repositories")
    subscriptions: Mapped[list[Subscribe]] = relationship(
        "Subscribe",
        back_populates="github_repository",
        cascade="all, delete-orphan",
    )


class Chat_link_code(Base):
    """One-time code that links a Telegram chat to a user through the bot."""

    __tablename__ = "chat_link_codes"

    code: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Refresh_token(Base):
    """A login session: the hash of its current refresh token.

    Refreshing replaces the hash, so a session is always a single row.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Github_event(Base):
    __tablename__ = "github_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column()


subscription_events = Table(
    "subscription_events",
    Base.metadata,
    Column(
        "subscription_id",
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "event_id",
        ForeignKey("github_events.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Subscribe(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("telegram_chat_id", "github_repository_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_chat_id: Mapped[int] = mapped_column(
        ForeignKey("telegram_chats.id", ondelete="CASCADE"),
    )
    github_repository_id: Mapped[int] = mapped_column(
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
    )

    telegram_chat: Mapped[Telegram_chat] = relationship(
        "Telegram_chat",
        back_populates="subscriptions",
    )
    github_repository: Mapped[Github_repository] = relationship(
        "Github_repository",
        back_populates="subscriptions",
    )
    events: Mapped[list[Github_event]] = relationship(
        "Github_event",
        secondary=subscription_events,
    )

    title: Mapped[str] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
