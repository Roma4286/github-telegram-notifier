from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"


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

    telegram_bot_token: str

    def _make_pg_url(self, user: str, password: str) -> str:
        return (
            f"postgresql+psycopg://{user}:{password}"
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


settings = Settings()
