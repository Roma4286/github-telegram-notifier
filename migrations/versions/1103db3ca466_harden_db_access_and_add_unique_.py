"""harden db access and add unique constraints

Revision ID: 1103db3ca466
Revises: 657c70b905ac
Create Date: 2026-12-10 13:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

from github_telegram_notifier.config import settings

# revision identifiers, used by Alembic.
revision: str = "1103db3ca466"
down_revision: str | Sequence[str] | None = "657c70b905ac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # The webhook service is the part open to the internet: it must not be
    # able to read password hashes and GitHub tokens
    op.execute(f"REVOKE ALL ON users FROM {settings.postgres_webhook_user}")

    # The duplicate checks in the code race with concurrent requests
    op.create_unique_constraint(
        "uq_github_repositories_user_url", "github_repositories", ["user_id", "url"]
    )
    op.create_unique_constraint(
        "uq_telegram_chats_user_chat", "telegram_chats", ["user_id", "chat_id"]
    )

    # The bot unlinks chats it was removed or blocked from
    op.execute(f"GRANT DELETE ON telegram_chats TO {settings.postgres_bot_user}")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"REVOKE DELETE ON telegram_chats FROM {settings.postgres_bot_user}")
    op.drop_constraint("uq_telegram_chats_user_chat", "telegram_chats", type_="unique")
    op.drop_constraint(
        "uq_github_repositories_user_url", "github_repositories", type_="unique"
    )
    op.execute(f"GRANT SELECT ON users TO {settings.postgres_webhook_user}")
