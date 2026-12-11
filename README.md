# Github Telegram Notifier
![CI](https://github.com/Roma4286/github-telegram-notifier/actions/workflows/ci.yml/badge.svg?branch=main)

Github Telegram Notifier delivers selected GitHub repository activity to Telegram chats. Add repositories, link your Telegram chats, and choose which event types should produce notifications. GitHub webhooks are verified and processed by the API; notifications are sent through RabbitMQ and delivered by the Telegram bot.

## Features

- Subscribe Telegram chats to GitHub repositories and selected event types.
- Receive formatted notifications for pushes, pull requests, issues, and published releases.
- Manage users, Telegram chats, repositories, and subscriptions through a REST API.
- Create and remove repository webhooks through the GitHub API using a user's GitHub token.
- Link chats to an account with a short-lived, one-time bot link code.
- Use separate PostgreSQL roles for API, webhook, and bot access.
- Retry failed Telegram deliveries and retain exhausted messages in a failed-notifications queue.
- Explore the API interactively through FastAPI's OpenAPI docs.

## Technology stack

- **Python 3.14**
- **FastAPI**, **Pydantic Settings**, and **Uvicorn** for the asynchronous REST API and webhook endpoint
- **aiogram 3** for the Telegram bot
- **PostgreSQL 17**, **SQLAlchemy 2** (async), **asyncpg**, and **Alembic** for persistence and migrations
- **RabbitMQ 4** and **aio-pika** for queued notification delivery
- **httpx** for GitHub API requests
- **pytest**, **pytest-asyncio**, and **Ruff** for tests, linting, and formatting
- **uv** for Python and dependency management; **Docker Compose** for local PostgreSQL and RabbitMQ

## Prerequisites

- Python 3.14
- [uv](https://docs.astral.sh/uv/)
- Docker with the Docker Compose plugin, or locally installed PostgreSQL 17 and RabbitMQ 4
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A GitHub token with permission to manage webhooks for the repositories you want to monitor
- A public HTTPS URL for the webhook endpoint when receiving events from GitHub

## Installation and configuration

1. Clone the repository and enter its directory:

   ```bash
   git clone https://github.com/Roma4286/github-telegram-notifier.git
   cd github-telegram-notifier
   ```

2. Create the local environment file:

   ```bash
   cp .env.example .env
   ```

3. Generate secrets and set them in `.env`. For example:

   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

   Use generated values for `JWT_SECRET_KEY`, `GITHUB_WEBHOOK_SECRET`, and `SECRETS_ENCRYPTION_KEY` (the base64-encoded value is a valid Fernet key). Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME` to your bot's credentials. Set `PUBLIC_WEBHOOK_URL` to the externally reachable base URL of this service, without a path; GitHub webhooks are received at `/webhook/github`. For local development, expose the API using an HTTPS tunnel and use its URL here.

   The example file supplies local PostgreSQL and RabbitMQ credentials and the separate database role credentials. Change the example credentials and secrets before deploying outside a local development environment.

4. Install the locked project dependencies:

   ```bash
   uv sync --locked
   ```

5. Start PostgreSQL and RabbitMQ using Docker Compose:

   ```bash
   docker compose up -d db rabbitmq
   ```

   Compose starts the backing services only; run the API and bot as separate processes below. PostgreSQL and RabbitMQ ports are bound to `127.0.0.1` by default.

6. Apply the database migrations:

   ```bash
   uv run alembic upgrade head
   ```

   Migrations create the application schema and its database roles. The configured PostgreSQL user must have permission to create roles.

## Running

Start the API and webhook receiver:

```bash
uv run uvicorn github_telegram_notifier.web.app:app --reload
```

By default, Uvicorn serves the API at `http://127.0.0.1:8000`. Interactive API documentation is available at `http://127.0.0.1:8000/docs`; the GitHub webhook endpoint is `/webhook/github`.

In a second terminal, start the Telegram bot and notification worker:

```bash
uv run python -m github_telegram_notifier.telegram
```

Register through the API, add a GitHub token and repositories, create a chat-link code, and open the resulting bot link to connect a Telegram chat. The token must be allowed to create repository webhooks (for classic tokens, use `repo` or `admin:repo_hook`; fine-grained tokens need the corresponding repository webhook-management permission). GitHub must be able to reach the configured webhook URL over HTTPS.

## Testing and quality checks

Run the test suite:

```bash
uv run pytest
```

Integration tests require a PostgreSQL database with the migrations applied. They are skipped when the database is unavailable; set `TESTS_REQUIRE_DB=1` to make its absence an error, as in CI.

Run the CI lint and formatting checks locally:

```bash
uv run ruff check .
uv run ruff format --check .
```

## Project layout

```text
src/github_telegram_notifier/
  web/                 FastAPI app, REST API, and GitHub webhook receiver
  telegram/             Telegram bot and queued notification worker
  repositories/          Database access layer
  config.py             Environment-based application settings
  messaging.py           RabbitMQ publisher and consumer
  models.py              SQLAlchemy models
migrations/              Alembic database migrations
tests/unit/              Unit tests
tests/integration/       API, database, bot, and webhook integration tests
```
