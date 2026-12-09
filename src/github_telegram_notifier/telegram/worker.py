import asyncio
import json
import logging

from aio_pika.abc import AbstractIncomingMessage
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramMigrateToChat,
    TelegramRetryAfter,
)
from aiolimiter import AsyncLimiter

from ..messaging import FAILED_QUEUE, QUEUE, Consumer, Publisher
from .chats import migrate_chat, unlink_chat
from .client import deliver_message

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
limiter = AsyncLimiter(25, 1)


def make_handler(publisher: Publisher):
    async def send_to_failed(
        chat_id: int, text: str, attempts: int, reason: str
    ) -> None:
        logger.error(
            "Message to chat %s failed after %s attempt(s): %s. Text: %r",
            chat_id,
            attempts,
            reason,
            text,
        )
        await publisher.publish(chat_id, text, attempts=attempts, queue=FAILED_QUEUE)

    async def retry(chat_id: int, text: str, attempts: int, reason: str) -> None:
        attempts += 1
        if attempts >= MAX_ATTEMPTS:
            await send_to_failed(chat_id, text, attempts, reason)
        else:
            await publisher.publish(chat_id, text, attempts=attempts)

    async def try_unlink(chat_id: int, reason: str) -> None:
        try:
            await unlink_chat(chat_id, reason)
        except Exception:
            logger.exception("Failed to unlink chat %s", chat_id)

    async def on_message(message: AbstractIncomingMessage) -> None:
        try:
            data = json.loads(message.body)
            chat_id, text = int(data["chat_id"]), str(data["text"])
            attempts = int(message.headers.get("attempts", 0))
        except (ValueError, KeyError, TypeError) as e:
            # requeueing it would bring it back forever
            logger.error("Dropping malformed message %r: %s", message.body, e)
            await message.reject(requeue=False)
            return

        try:
            async with limiter:
                await deliver_message(chat_id, text)
        except TelegramRetryAfter as e:
            logger.warning("429 for chat %s, sleeping %ss", chat_id, e.retry_after)
            await asyncio.sleep(e.retry_after)
            await retry(chat_id, text, attempts, "rate limited by Telegram")
        except TelegramMigrateToChat as e:
            await migrate_chat(chat_id, e.migrate_to_chat_id)
            await publisher.publish(e.migrate_to_chat_id, text, attempts=attempts)
        except TelegramForbiddenError as e:
            # the bot was blocked by the user or removed from the group
            await try_unlink(chat_id, e.message)
            await send_to_failed(chat_id, text, attempts + 1, e.message)
        except TelegramBadRequest as e:
            if "chat not found" in e.message.lower():
                await try_unlink(chat_id, e.message)
            await send_to_failed(chat_id, text, attempts + 1, e.message)
        except TelegramAPIError as e:
            await retry(chat_id, text, attempts, e.message)
        except Exception as e:
            logger.exception("Unexpected error delivering to chat %s", chat_id)
            await retry(chat_id, text, attempts, repr(e))
        await message.ack()

    return on_message


async def run_worker() -> None:
    publisher = Publisher()
    consumer = Consumer(prefetch_count=10)

    await publisher.start()
    try:
        await consumer.start(make_handler(publisher))
        logger.info("Worker consuming queue %r", QUEUE)
        await asyncio.Future()
    finally:
        await consumer.stop()
        await publisher.stop()
