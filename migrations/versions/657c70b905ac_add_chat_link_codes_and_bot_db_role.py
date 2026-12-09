"""add chat link codes and bot db role

Revision ID: 657c70b905ac
Revises: d1528ae43a88
Create Date: 2026-12-10 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from github_telegram_notifier.config import settings

# revision identifiers, used by Alembic.
revision: str = "657c70b905ac"
down_revision: str | Sequence[str] | None = "d1528ae43a88"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_SUBSCRIBE = "subscribe(integer, bigint, varchar, varchar, varchar[], integer)"
NEW_SUBSCRIBE = "subscribe(integer, integer, varchar, varchar, varchar[], integer)"

# Subscribes an existing chat of the user (by its id in telegram_chats).
# Unlike the previous version it never creates the chat: a chat appears
# only when its owner links it through the bot.
NEW_SUBSCRIBE_SQL = """
        CREATE PROCEDURE subscribe(
            p_user_id integer,
            p_chat_pk integer,
            p_repo_url varchar,
            p_title varchar,
            p_event_codes varchar[],
            INOUT p_subscription_id integer DEFAULT NULL
        )
        LANGUAGE plpgsql AS $$
        DECLARE
            v_repo_pk integer;
            v_unknown text;
        BEGIN
            IF coalesce(cardinality(p_event_codes), 0) = 0 THEN
                RAISE EXCEPTION 'At least one event is required'
                    USING ERRCODE = 'invalid_parameter_value';
            END IF;

            SELECT string_agg(DISTINCT code, ', ') INTO v_unknown
            FROM unnest(p_event_codes) AS code
            WHERE code NOT IN (SELECT ge.code FROM github_events ge);

            IF v_unknown IS NOT NULL THEN
                RAISE EXCEPTION 'Unknown GitHub events: %', v_unknown
                    USING ERRCODE = 'invalid_parameter_value';
            END IF;

            -- chats are only created by the bot, after the owner confirmed them
            IF NOT EXISTS (
                SELECT 1 FROM telegram_chats
                WHERE id = p_chat_pk AND user_id = p_user_id
            ) THEN
                RAISE EXCEPTION 'Telegram chat % not found', p_chat_pk
                    USING ERRCODE = 'no_data_found';
            END IF;

            SELECT id INTO v_repo_pk
            FROM github_repositories
            WHERE user_id = p_user_id AND url = p_repo_url
            ORDER BY id LIMIT 1;

            IF v_repo_pk IS NULL THEN
                INSERT INTO github_repositories (user_id, url)
                VALUES (p_user_id, p_repo_url)
                RETURNING id INTO v_repo_pk;
            END IF;

            INSERT INTO subscriptions (telegram_chat_id, github_repository_id, title)
            VALUES (p_chat_pk, v_repo_pk, p_title)
            ON CONFLICT (telegram_chat_id, github_repository_id)
                DO UPDATE SET title = EXCLUDED.title
            RETURNING id INTO p_subscription_id;

            DELETE FROM subscription_events
            WHERE subscription_id = p_subscription_id;

            INSERT INTO subscription_events (subscription_id, event_id)
            SELECT p_subscription_id, id
            FROM github_events
            WHERE code = ANY (p_event_codes);
        END
        $$
"""

# The previous version, restored on downgrade
OLD_SUBSCRIBE_SQL = """
        CREATE PROCEDURE subscribe(
            p_user_id integer,
            p_chat_id bigint,
            p_repo_url varchar,
            p_title varchar,
            p_event_codes varchar[],
            INOUT p_subscription_id integer DEFAULT NULL
        )
        LANGUAGE plpgsql AS $$
        DECLARE
            v_chat_pk integer;
            v_repo_pk integer;
            v_unknown text;
        BEGIN
            IF coalesce(cardinality(p_event_codes), 0) = 0 THEN
                RAISE EXCEPTION 'At least one event is required'
                    USING ERRCODE = 'invalid_parameter_value';
            END IF;

            SELECT string_agg(DISTINCT code, ', ') INTO v_unknown
            FROM unnest(p_event_codes) AS code
            WHERE code NOT IN (SELECT ge.code FROM github_events ge);

            IF v_unknown IS NOT NULL THEN
                RAISE EXCEPTION 'Unknown GitHub events: %', v_unknown
                    USING ERRCODE = 'invalid_parameter_value';
            END IF;

            SELECT id INTO v_chat_pk
            FROM telegram_chats
            WHERE user_id = p_user_id AND chat_id = p_chat_id
            ORDER BY id LIMIT 1;

            IF v_chat_pk IS NULL THEN
                INSERT INTO telegram_chats (user_id, chat_id)
                VALUES (p_user_id, p_chat_id)
                RETURNING id INTO v_chat_pk;
            END IF;

            SELECT id INTO v_repo_pk
            FROM github_repositories
            WHERE user_id = p_user_id AND url = p_repo_url
            ORDER BY id LIMIT 1;

            IF v_repo_pk IS NULL THEN
                INSERT INTO github_repositories (user_id, url)
                VALUES (p_user_id, p_repo_url)
                RETURNING id INTO v_repo_pk;
            END IF;

            INSERT INTO subscriptions (telegram_chat_id, github_repository_id, title)
            VALUES (v_chat_pk, v_repo_pk, p_title)
            ON CONFLICT (telegram_chat_id, github_repository_id)
                DO UPDATE SET title = EXCLUDED.title
            RETURNING id INTO p_subscription_id;

            DELETE FROM subscription_events
            WHERE subscription_id = p_subscription_id;

            INSERT INTO subscription_events (subscription_id, event_id)
            SELECT p_subscription_id, id
            FROM github_events
            WHERE code = ANY (p_event_codes);
        END
        $$
"""


def _grant_subscribe(signature: str) -> None:
    op.execute(f"REVOKE ALL ON PROCEDURE {signature} FROM PUBLIC")
    op.execute(
        f"GRANT EXECUTE ON PROCEDURE {signature} TO {settings.postgres_api_user}"
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "chat_link_codes",
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("code"),
    )
    # default privileges gave the read-only webhook service access to it
    op.execute(f"REVOKE ALL ON chat_link_codes FROM {settings.postgres_webhook_user}")

    # Chats added by hand were never confirmed by their owners
    op.execute("DELETE FROM telegram_chats")

    op.execute(f"DROP PROCEDURE {OLD_SUBSCRIBE}")
    op.execute(NEW_SUBSCRIBE_SQL)
    _grant_subscribe(NEW_SUBSCRIBE)

    # The bot links chats: it needs only the link codes and the chats
    bot_user = settings.postgres_bot_user
    op.execute(
        f"CREATE ROLE {bot_user} LOGIN PASSWORD '{settings.postgres_bot_password}'"
    )
    op.execute(f"GRANT SELECT, DELETE ON chat_link_codes TO {bot_user}")
    op.execute(f"GRANT SELECT, INSERT ON telegram_chats TO {bot_user}")
    # a group that becomes a supergroup gets a new chat id
    op.execute(f"GRANT UPDATE (chat_id, title) ON telegram_chats TO {bot_user}")
    op.execute(f"GRANT USAGE ON SEQUENCE telegram_chats_id_seq TO {bot_user}")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"DROP OWNED BY {settings.postgres_bot_user}")
    op.execute(f"DROP ROLE {settings.postgres_bot_user}")

    op.execute(f"DROP PROCEDURE {NEW_SUBSCRIBE}")
    op.execute(OLD_SUBSCRIBE_SQL)
    _grant_subscribe(OLD_SUBSCRIBE)

    op.drop_table("chat_link_codes")
