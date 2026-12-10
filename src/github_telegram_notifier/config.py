from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

GITHUB_WEBHOOK_PATH = "/webhook/github"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_PATH, env_ignore_empty=True, extra="ignore"
    )

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str

    postgres_webhook_user: str
    postgres_webhook_password: str

    postgres_api_user: str
    postgres_api_password: str

    postgres_bot_user: str
    postgres_bot_password: str

    github_webhook_secret: str
    public_webhook_url: str

    @property
    def github_webhook_url(self) -> str:
        return self.public_webhook_url.rstrip("/") + GITHUB_WEBHOOK_PATH

    secrets_encryption_key: str

    jwt_secret_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_host: str = "127.0.0.1"
    rabbitmq_port: int = 5672

    @property
    def rabbitmq_url(self) -> str:
        return (
            f"amqp://{self.rabbitmq_user}:{self.rabbitmq_password}"
            f"@{self.rabbitmq_host}:{self.rabbitmq_port}/"
        )

    telegram_bot_token: str
    telegram_bot_username: str
    chat_link_code_ttl_minutes: int = 10

    origins: list[str]

    def _make_pg_url(self, user: str, password: str) -> str:
        return (
            f"postgresql+asyncpg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def pg_url(self) -> str:
        return self._make_pg_url(self.postgres_user, self.postgres_password)

    @property
    def webhook_pg_url(self) -> str:
        return self._make_pg_url(
            self.postgres_webhook_user, self.postgres_webhook_password
        )

    @property
    def api_pg_url(self) -> str:
        return self._make_pg_url(self.postgres_api_user, self.postgres_api_password)

    @property
    def bot_pg_url(self) -> str:
        return self._make_pg_url(self.postgres_bot_user, self.postgres_bot_password)


settings = Settings()
