import json

import pytest
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramMigrateToChat,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.methods import SendMessage
from aiolimiter import AsyncLimiter

from github_telegram_notifier.messaging import FAILED_QUEUE, QUEUE
from github_telegram_notifier.telegram import worker
from github_telegram_notifier.telegram.worker import MAX_ATTEMPTS

METHOD = SendMessage(chat_id=1, text="x")


class FakeMessage:
    def __init__(self, body: bytes, attempts: int = 0):
        self.body = body
        self.headers = {"attempts": attempts}
        self.outcome: str | None = None

    async def ack(self):
        self.outcome = "ack"

    async def reject(self, requeue: bool):
        self.outcome = f"reject(requeue={requeue})"


class FakePublisher:
    def __init__(self):
        self.published: list[tuple[str, int, int]] = []

    async def publish(self, chat_id, text, *, attempts=0, queue=QUEUE):
        self.published.append((queue, chat_id, attempts))


class Env:
    """Runs the worker's handler with Telegram and the database replaced."""

    def __init__(self, monkeypatch):
        self.monkeypatch = monkeypatch
        self.publisher = FakePublisher()
        self.unlinked: list[int] = []
        self.migrated: list[tuple[int, int]] = []
        self.delivered: list[tuple[int, str]] = []

        async def unlink_chat(chat_id, reason):
            self.unlinked.append(chat_id)

        async def migrate_chat(old, new):
            self.migrated.append((old, new))

        monkeypatch.setattr(worker, "unlink_chat", unlink_chat)
        monkeypatch.setattr(worker, "migrate_chat", migrate_chat)
        # the shared limiter is bound to the event loop of the first test
        monkeypatch.setattr(worker, "limiter", AsyncLimiter(1000, 1))
        self.fail_with(None)

    def fail_with(self, error: Exception | None):
        async def deliver(chat_id, text):
            if error is not None:
                raise error
            self.delivered.append((chat_id, text))

        self.monkeypatch.setattr(worker, "deliver_message", deliver)

    async def handle(self, body: bytes | None = None, attempts: int = 0):
        body = body or json.dumps({"chat_id": 5, "text": "hi"}).encode()
        message = FakeMessage(body, attempts)
        await worker.make_handler(self.publisher)(message)
        return message


@pytest.fixture
def env(monkeypatch):
    return Env(monkeypatch)


async def test_delivers_and_acks(env):
    message = await env.handle()
    assert env.delivered == [(5, "hi")]
    assert message.outcome == "ack"
    assert env.publisher.published == []


@pytest.mark.parametrize(
    "body", [b"{not json", b'{"text": "x"}', b'{"chat_id": "abc", "text": "x"}', b"[]"]
)
async def test_malformed_message_is_dropped_not_requeued(env, body, caplog):
    message = await env.handle(body)
    assert message.outcome == "reject(requeue=False)"
    assert env.publisher.published == []
    assert "Dropping malformed message" in caplog.text


async def test_rate_limit_is_retried_with_a_counter(env):
    env.fail_with(TelegramRetryAfter(METHOD, "Too Many Requests", retry_after=0))
    message = await env.handle(attempts=1)
    assert env.publisher.published == [(QUEUE, 5, 2)]
    assert message.outcome == "ack"


async def test_rate_limit_gives_up_after_max_attempts(env, caplog):
    env.fail_with(TelegramRetryAfter(METHOD, "Too Many Requests", retry_after=0))
    await env.handle(attempts=MAX_ATTEMPTS - 1)
    assert env.publisher.published == [(FAILED_QUEUE, 5, MAX_ATTEMPTS)]
    assert "failed after 5 attempt(s)" in caplog.text


async def test_other_api_errors_are_retried(env):
    env.fail_with(TelegramNetworkError(METHOD, "timeout"))
    await env.handle()
    assert env.publisher.published == [(QUEUE, 5, 1)]


async def test_unexpected_errors_are_retried_too(env):
    env.fail_with(RuntimeError("boom"))
    message = await env.handle()
    assert env.publisher.published == [(QUEUE, 5, 1)]
    assert message.outcome == "ack"


async def test_blocked_bot_unlinks_the_chat(env, caplog):
    env.fail_with(TelegramForbiddenError(METHOD, "Forbidden: bot was blocked"))
    await env.handle()
    assert env.unlinked == [5]
    assert env.publisher.published == [(FAILED_QUEUE, 5, 1)]
    # the failed message is logged with its text before it is parked
    assert "Text: 'hi'" in caplog.text


async def test_missing_chat_unlinks_the_chat(env):
    env.fail_with(TelegramBadRequest(METHOD, "Bad Request: chat not found"))
    await env.handle()
    assert env.unlinked == [5]
    assert env.publisher.published == [(FAILED_QUEUE, 5, 1)]


async def test_other_bad_requests_keep_the_chat(env):
    env.fail_with(TelegramBadRequest(METHOD, "Bad Request: can't parse entities"))
    await env.handle()
    assert env.unlinked == []
    assert env.publisher.published == [(FAILED_QUEUE, 5, 1)]


async def test_migrated_group_gets_the_message_at_its_new_id(env):
    env.fail_with(TelegramMigrateToChat(METHOD, "upgraded", migrate_to_chat_id=-1009))
    await env.handle(attempts=2)
    assert env.migrated == [(5, -1009)]
    assert env.publisher.published == [(QUEUE, -1009, 2)]
