"""create db roles

Revision ID: d49a17e46ac2
Revises: 46c8041dee11
Create Date: 2026-10-27 20:11:00.716460

"""

from collections.abc import Sequence

from alembic import op

from github_telegram_notifier.config import settings

# revision identifiers, used by Alembic.
revision: str = "d49a17e46ac2"
down_revision: str | Sequence[str] | None = "46c8041dee11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WEBHOOK_TABLE_PRIVILEGES = "SELECT"
API_TABLE_PRIVILEGES = "SELECT, INSERT, UPDATE, DELETE"


def upgrade() -> None:
    """Upgrade schema."""
    webhook_user = settings.postgres_webhook_user
    webhook_password = settings.postgres_webhook_password
    api_user = settings.postgres_api_user
    api_password = settings.postgres_api_password

    # webhook service can only read
    op.execute(f"CREATE ROLE {webhook_user} LOGIN PASSWORD '{webhook_password}'")
    op.execute(
        f"GRANT {WEBHOOK_TABLE_PRIVILEGES} ON ALL TABLES IN SCHEMA public "
        f"TO {webhook_user}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT {WEBHOOK_TABLE_PRIVILEGES} ON TABLES TO {webhook_user}"
    )
    op.execute(f"REVOKE ALL ON alembic_version FROM {webhook_user}")

    # api can read and edit data
    op.execute(f"CREATE ROLE {api_user} LOGIN PASSWORD '{api_password}'")
    op.execute(
        f"GRANT {API_TABLE_PRIVILEGES} ON ALL TABLES IN SCHEMA public TO {api_user}"
    )
    op.execute(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {api_user}")
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT {API_TABLE_PRIVILEGES} ON TABLES TO {api_user}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT USAGE ON SEQUENCES TO {api_user}"
    )
    op.execute(f"REVOKE ALL ON alembic_version FROM {api_user}")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"DROP OWNED BY {settings.postgres_api_user}")
    op.execute(f"DROP ROLE {settings.postgres_api_user}")
    op.execute(f"DROP OWNED BY {settings.postgres_webhook_user}")
    op.execute(f"DROP ROLE {settings.postgres_webhook_user}")
