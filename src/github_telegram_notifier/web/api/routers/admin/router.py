import json
from typing import Any

import aio_pika
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .....config import settings
from .....messaging import FAILED_QUEUE, declare_queues
from .....models import Github_repository, Subscribe, Telegram_chat, User, UserRole
from .....repositories.user_repository import UserRepository
from ...deps import CurrentUser, SessionDep
from .schemes import (
    AdminStatsResponse,
    AdminUserItem,
    FailedNotificationItem,
    FailedNotificationsListResponse,
    PurgeFailedQueueResponse,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _ensure_admin(user: User) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return user


async def get_system_counts(session: AsyncSession) -> dict[str, int]:
    users_count = await session.scalar(select(func.count(User.id))) or 0
    repos_count = await session.scalar(select(func.count(Github_repository.id))) or 0
    chats_count = await session.scalar(select(func.count(Telegram_chat.id))) or 0
    subscriptions_count = await session.scalar(select(func.count(Subscribe.id))) or 0
    return {
        "users_count": users_count,
        "repositories_count": repos_count,
        "chats_count": chats_count,
        "subscriptions_count": subscriptions_count,
    }


def _decode_payload(raw_body: bytes) -> dict[str, Any] | str:
    text = raw_body.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else text
    except json.JSONDecodeError:
        return text


@router.get("/users", response_model=list[AdminUserItem])
async def list_users(
    user: CurrentUser,
    session: SessionDep,
) -> list[AdminUserItem]:
    _ensure_admin(user)
    users_data = await UserRepository(session).get_all_with_stats()
    return [AdminUserItem.model_validate(item) for item in users_data]


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    user: CurrentUser,
    session: SessionDep,
) -> None:
    _ensure_admin(user)
    if user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own admin account",
        )
    target_user = await session.get(User, user_id)
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    await UserRepository(session).delete(target_user)


@router.get("/stats", response_model=AdminStatsResponse)
async def get_stats(
    user: CurrentUser,
    session: SessionDep,
) -> AdminStatsResponse:
    _ensure_admin(user)
    counts = await get_system_counts(session)
    return AdminStatsResponse(**counts)


@router.get("/notifications/failed", response_model=FailedNotificationsListResponse)
async def list_failed_notifications(
    user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=500),
) -> FailedNotificationsListResponse:
    _ensure_admin(user)
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    items: list[FailedNotificationItem] = []
    requeued: list[aio_pika.IncomingMessage] = []
    try:
        async with connection.channel() as channel:
            await declare_queues(channel)
            queue = await channel.get_queue(FAILED_QUEUE, ensure=True)
            for _ in range(limit):
                msg = await queue.get(no_ack=False, fail=False)
                if msg is None:
                    break
                requeued.append(msg)
                raw_attempts = msg.headers.get("attempts") if msg.headers else None
                attempts = (
                    int(raw_attempts)
                    if isinstance(raw_attempts, (int, str))
                    and str(raw_attempts).isdigit()
                    else None
                )
                items.append(
                    FailedNotificationItem(
                        delivery_tag=msg.delivery_tag or 0,
                        redelivered=bool(msg.redelivered),
                        attempts=attempts,
                        content_type=msg.content_type,
                        payload=_decode_payload(msg.body),
                    )
                )
            for msg in reversed(requeued):
                await msg.nack(requeue=True)
    finally:
        await connection.close()

    return FailedNotificationsListResponse(
        queue=FAILED_QUEUE,
        count=len(items),
        items=items,
    )


@router.delete("/notifications/failed", response_model=PurgeFailedQueueResponse)
async def clear_failed_notifications(
    user: CurrentUser,
) -> PurgeFailedQueueResponse:
    _ensure_admin(user)
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    try:
        async with connection.channel() as channel:
            await declare_queues(channel)
            queue = await channel.get_queue(FAILED_QUEUE, ensure=True)
            purge_result = await queue.purge()
    finally:
        await connection.close()

    if isinstance(purge_result, int):
        purged_count = purge_result
    else:
        purged_count = int(getattr(purge_result, "message_count", 0) or 0)

    return PurgeFailedQueueResponse(
        queue=FAILED_QUEUE,
        purged_count=purged_count,
    )
