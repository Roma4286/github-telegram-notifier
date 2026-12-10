"""add refresh tokens

Revision ID: b541e0730203
Revises: 1103db3ca466
Create Date: 2026-12-10 10:47:57.140007

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from github_telegram_notifier.config import settings

# revision identifiers, used by Alembic.
revision: str = "b541e0730203"
down_revision: str | Sequence[str] | None = "1103db3ca466"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    # default privileges gave the read-only webhook service access to it
    op.execute(f"REVOKE ALL ON refresh_tokens FROM {settings.postgres_webhook_user}")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("refresh_tokens")
