import random
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from github_telegram_notifier.config import settings
from github_telegram_notifier.repositories import (
    ChatLinkCodeRepository,
    TelegramChatRepository,
)
from github_telegram_notifier.telegram.db import engine as bot_engine
from github_telegram_notifier.telegram.db import session_maker as bot_session_maker
from github_telegram_notifier.web.api import services
from github_telegram_notifier.web.api.db import engine as api_engine
from github_telegram_notifier.web.api.db import session_maker as api_session_maker
from github_telegram_notifier.web.app import app
from github_telegram_notifier.web.webhook_service.db import engine as webhook_engine
from github_telegram_notifier.web.webhook_service.github_client import (
    GithubError,
    InvalidTokenError,
)

# every row a test creates hangs off a user with this prefix
USER_PREFIX = "pytest_"
BAD_TOKEN = "bad-token"


def random_chat_id() -> int:
    """A chat id no real chat has: unlinking deletes by chat id for all users."""
    return -(10**15) - random.randrange(10**9)


@pytest.fixture(autouse=True)
async def database() -> AsyncIterator[None]:
    """Removes test data and releases the app's connections after each test.

    The app's engines are module-level, but each test runs in its own event
    loop: connections must not outlive the loop they were opened in.
    """
    yield
    admin = create_async_engine(settings.pg_url)
    async with admin.begin() as connection:
        await connection.execute(
            text("DELETE FROM users WHERE username LIKE :prefix"),
            {"prefix": USER_PREFIX.replace("_", r"\_") + "%"},
        )
    await admin.dispose()
    for engine in (api_engine, webhook_engine, bot_engine):
        await engine.dispose()


@pytest.fixture
async def admin_session() -> AsyncIterator[AsyncSession]:
    """A superuser session for checks the app's roles are not allowed to do."""
    engine = create_async_engine(settings.pg_url)
    async with AsyncSession(engine) as session:
        yield session
    await engine.dispose()


class FakeGithub:
    """Stands in for the GitHub API in the API services."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.failing: set[str] = set()
        self._next_id = 1000

    async def check_token(self, token: str) -> None:
        if token == BAD_TOKEN:
            raise InvalidTokenError("GitHub token is invalid, expired or revoked")

    async def create_webhook(self, token: str, full_name: str, events: list[str]):
        self.calls.append(("create", full_name))
        if full_name in self.failing:
            raise GithubError("No access: you need admin rights on the repository")
        self._next_id += 1
        return self._next_id

    async def delete_webhook(self, token: str, full_name: str, hook_id: int):
        self.calls.append(("delete", full_name, hook_id))
        if full_name in self.failing:
            raise GithubError("GitHub token is invalid, expired or revoked")


@pytest.fixture(autouse=True)
def github(monkeypatch) -> FakeGithub:
    fake = FakeGithub()
    monkeypatch.setattr(services, "check_token", fake.check_token)
    monkeypatch.setattr(services, "create_webhook", fake.create_webhook)
    monkeypatch.setattr(services, "delete_webhook", fake.delete_webhook)
    return fake


class FakePublisher:
    """Stands in for RabbitMQ: records what the webhook service would queue."""

    def __init__(self):
        self.sent: list[tuple[list[int], str]] = []

    async def publish_many(self, chat_ids: list[int], text: str) -> None:
        self.sent.append((sorted(chat_ids), text))


@pytest.fixture
def publisher() -> FakePublisher:
    return FakePublisher()


@pytest.fixture
async def client(publisher) -> AsyncIterator[httpx.AsyncClient]:
    # the app's lifespan (which connects to RabbitMQ) is not run
    app.state.publisher = publisher
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@dataclass
class User:
    id: int
    username: str
    headers: dict[str, str]


MakeUser = Callable[..., Awaitable[User]]


@pytest.fixture
def make_user(client) -> MakeUser:
    async def make(*, github_token: str | None = None) -> User:
        username = f"{USER_PREFIX}{uuid.uuid4().hex[:12]}"
        password = "password123"
        r = await client.post(
            "/api/auth/register", json={"username": username, "password": password}
        )
        assert r.status_code == 201, r.text
        r = await client.post(
            "/api/auth/token", data={"username": username, "password": password}
        )
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        me = (await client.get("/api/users/me", headers=headers)).json()
        user = User(id=me["id"], username=username, headers=headers)
        if github_token is not None:
            r = await client.put(
                "/api/users/me/github-token",
                headers=headers,
                json={"token": github_token},
            )
            assert r.status_code == 204, r.text
        return user

    return make


@pytest.fixture
async def user(make_user) -> User:
    return await make_user(github_token="good-token")


LinkChat = Callable[..., Awaitable[int]]


@pytest.fixture
def link_chat() -> LinkChat:
    """Links a chat the way the bot does on /start <code>. Returns its id."""

    async def link(user: User, chat_id: int | None = None, title: str = "chat"):
        async with api_session_maker() as session:
            link = await ChatLinkCodeRepository(session).create(
                user_id=user.id, ttl=timedelta(minutes=5)
            )
        async with bot_session_maker() as session:
            user_id = await ChatLinkCodeRepository(session).consume(link.code)
            chat = await TelegramChatRepository(session).create(
                user_id=user_id, chat_id=chat_id or random_chat_id(), title=title
            )
        return chat.id

    return link
