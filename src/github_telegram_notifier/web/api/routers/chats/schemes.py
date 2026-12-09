from datetime import datetime

from pydantic import BaseModel, Field

from ...fields import ORMModel, Title


class ChatLinkOut(BaseModel):
    code: str
    private_chat_url: str = Field(
        description="Opens the bot: links your private chat with it"
    )
    group_chat_url: str = Field(
        description="Adds the bot to a group you choose and links that group"
    )
    command: str = Field(
        description="Or send this to the bot in an already added group"
    )
    expires_at: datetime


class ChatUpdate(BaseModel):
    title: Title | None


class ChatOut(ORMModel):
    id: int
    chat_id: int
    title: str | None
    created_at: datetime
