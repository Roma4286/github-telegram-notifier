import asyncio
import json
import logging

from aio_pika.abc import AbstractIncomingMessage
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiolimiter import AsyncLimiter

from ..messaging import FAILED_QUEUE, QUEUE, Consumer, Publisher
from .client import deliver_message

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
limiter = AsyncLimiter(25, 1)


def make_handler(publisher: Publisher):
    async def on_message(message: AbstractIncomingMessage) -> None:
        data = json.loads(message.body)
        chat_id, text = data["chat_id"], data["text"]
        attempts = int(message.headers.get("attempts", 0))

        try:
            async with limiter:
                await deliver_message(chat_id, text)
        except TelegramRetryAfter as e:
            logger.warning("429 for chat %s, sleeping %ss", chat_id, e.retry_after)
            await asyncio.sleep(e.retry_after)
            await message.nack(requeue=True)
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            logger.warning("Dropping message for chat %s: %s", chat_id, e)
            await publisher.publish(
                chat_id, text, attempts=attempts, queue=FAILED_QUEUE
            )
            await message.ack()
        except TelegramAPIError as e:
            if attempts + 1 >= MAX_ATTEMPTS:
                logger.error("Giving up on chat %s: %s", chat_id, e)
                await publisher.publish(
                    chat_id, text, attempts=attempts + 1, queue=FAILED_QUEUE
                )
            else:
                await publisher.publish(chat_id, text, attempts=attempts + 1)
            await message.ack()
        else:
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
