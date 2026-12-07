"""add github events and subscription events

Revision ID: fde89830b918
Revises: d49a17e46ac2
Create Date: 2026-12-07 15:53:32.842069

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fde89830b918"
down_revision: str | Sequence[str] | None = "d49a17e46ac2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Справочник событий
    github_events = op.create_table(
        "github_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.bulk_insert(
        github_events,
        [
            {"code": "push", "title": "Push"},
            {"code": "pull_request", "title": "Pull request"},
            {"code": "issues", "title": "Issues"},
            {"code": "release", "title": "Release"},
        ],
    )

    # 2. subscriptions: заменяем составной PK на суррогатный id
    op.drop_constraint("subscriptions_pkey", "subscriptions", type_="primary")
    op.add_column(
        "subscriptions",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
    )
    op.create_primary_key("subscriptions_pkey", "subscriptions", ["id"])
    op.create_unique_constraint(
        "uq_subscriptions_chat_repo",
        "subscriptions",
        ["telegram_chat_id", "github_repository_id"],
    )

    # 3. Связующая таблица (теперь subscriptions.id уже существует)
    op.create_table(
        "subscription_events",
        sa.Column("subscription_id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["github_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("subscription_id", "event_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("subscription_events")

    op.drop_constraint("uq_subscriptions_chat_repo", "subscriptions", type_="unique")
    op.drop_constraint("subscriptions_pkey", "subscriptions", type_="primary")
    op.drop_column("subscriptions", "id")
    op.create_primary_key(
        "subscriptions_pkey",
        "subscriptions",
        ["telegram_chat_id", "github_repository_id"],
    )

    op.drop_table("github_events")
