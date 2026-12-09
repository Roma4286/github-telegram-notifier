from datetime import datetime

from pydantic import BaseModel, Field

from ...fields import ORMModel, Title


class ChatCreate(BaseModel):
    chat_id: int = Field(description="Telegram chat id", examples=[123456789])
    title: Title | None = None


class ChatUpdate(BaseModel):
    title: Title | None


class ChatOut(ORMModel):
    id: int
    chat_id: int
    title: str | None
    created_at: datetime
