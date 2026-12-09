from datetime import datetime

from pydantic import BaseModel, Field

from ...fields import EventCodes, ORMModel, RepoUrl, Title
from ..chats.schemes import ChatOut
from ..events.schemes import EventOut
from ..repositories.schemes import RepositoryOut


class SubscriptionCreate(BaseModel):
    chat_id: int = Field(description="Telegram chat id", examples=[123456789])
    repository_url: RepoUrl
    title: Title
    events: EventCodes


class SubscriptionUpdate(BaseModel):
    title: Title | None = None
    events: EventCodes | None = None


class SubscriptionOut(ORMModel):
    id: int
    title: str
    telegram_chat: ChatOut
    github_repository: RepositoryOut
    events: list[EventOut]
    created_at: datetime
