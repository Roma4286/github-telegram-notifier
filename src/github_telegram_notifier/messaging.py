import json
from collections.abc import Awaitable, Callable

import aio_pika
from aio_pika.abc import (
    AbstractIncomingMessage,
    AbstractRobustChannel,
    AbstractRobustConnection,
)

from .config import settings

QUEUE = "notifications"
FAILED_QUEUE = "notifications.failed"


async def declare_queues(channel: AbstractRobustChannel):
    await channel.declare_queue(FAILED_QUEUE, durable=True)
    return await channel.declare_queue(QUEUE, durable=True)


class Publisher:
    def __init__(self) -> None:
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None

    async def start(self) -> None:
        self._connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        self._channel = await self._connection.channel()
        await declare_queues(self._channel)

    async def stop(self) -> None:
        if self._connection:
            await self._connection.close()

    async def publish(
        self, chat_id: int, text: str, *, attempts: int = 0, queue: str = QUEUE
    ) -> None:
        assert self._channel is not None
        message = aio_pika.Message(
            body=json.dumps({"chat_id": chat_id, "text": text}).encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type="application/json",
            headers={"attempts": attempts},
        )
        await self._channel.default_exchange.publish(message, routing_key=queue)

    async def publish_many(self, chat_ids: list[int], text: str) -> None:
        for chat_id in chat_ids:
            await self.publish(chat_id, text)


MessageHandler = Callable[[AbstractIncomingMessage], Awaitable[None]]


class Consumer:
    def __init__(self, prefetch_count: int = 10) -> None:
        self._prefetch_count = prefetch_count
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None

    async def start(self, handler: MessageHandler) -> None:
        self._connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=self._prefetch_count)
        queue = await declare_queues(self._channel)
        await queue.consume(handler)

    async def stop(self) -> None:
        if self._connection:
            await self._connection.close()
