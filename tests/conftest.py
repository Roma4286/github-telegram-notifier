"""Test layout.

tests/unit         no database, network or message broker
tests/integration  a migrated PostgreSQL from .env (`alembic upgrade head`);
                   skipped when it is unreachable, unless TESTS_REQUIRE_DB
                   is set (as in CI). GitHub, RabbitMQ and Telegram are
                   always replaced with fakes.
"""

import asyncio
import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from github_telegram_notifier.config import settings


def _database_ready() -> bool:
    async def check() -> bool:
        # without a timeout an unreachable host can hang for a minute
        engine = create_async_engine(settings.pg_url, connect_args={"timeout": 5})
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1 FROM alembic_version"))
            return True
        except OSError, SQLAlchemyError:
            return False
        finally:
            await engine.dispose()

    return asyncio.run(check())


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]):
    db_items = [item for item in items if "integration" in item.path.parts]
    for item in db_items:
        item.add_marker(pytest.mark.db)
    if db_items and not _database_ready():
        if os.environ.get("TESTS_REQUIRE_DB"):
            raise pytest.UsageError("TESTS_REQUIRE_DB is set, but PostgreSQL is not")
        skip = pytest.mark.skip(reason="migrated PostgreSQL is not available")
        for item in db_items:
            item.add_marker(skip)
