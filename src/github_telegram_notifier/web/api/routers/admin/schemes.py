from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from .....models import UserRole


class AdminUserItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: UserRole
    has_github_token: bool
    created_at: datetime
    repositories_count: int = 0
    chats_count: int = 0
    subscriptions_count: int = 0


class AdminStatsResponse(BaseModel):
    users_count: int
    repositories_count: int
    chats_count: int
    subscriptions_count: int


class FailedNotificationItem(BaseModel):
    delivery_tag: int
    redelivered: bool
    attempts: int | None = None
    content_type: str | None = None
    payload: dict[str, Any] | str


class FailedNotificationsListResponse(BaseModel):
    queue: str
    count: int
    items: list[FailedNotificationItem]


class PurgeFailedQueueResponse(BaseModel):
    queue: str
    purged_count: int
