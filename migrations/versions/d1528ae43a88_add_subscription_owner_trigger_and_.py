"""add subscription owner trigger and subscribe procedure

Revision ID: d1528ae43a88
Revises: 25b129f33622
Create Date: 2026-12-09 23:35:07.715748

"""

from collections.abc import Sequence

from alembic import op

from github_telegram_notifier.config import settings

# revision identifiers, used by Alembic.
revision: str = "d1528ae43a88"
down_revision: str | Sequence[str] | None = "25b129f33622"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SUBSCRIBE_SIGNATURE = "subscribe(integer, bigint, varchar, varchar, varchar[], integer)"


def upgrade() -> None:
    """Upgrade schema."""
    # A subscription may only link a chat and a repository of the same user.
    # This spans several tables, so neither FK nor CHECK can express it.
    op.execute(
        """
        CREATE FUNCTION check_subscription_owner() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            chat_owner integer;
            repo_owner integer;
        BEGIN
            SELECT user_id INTO chat_owner
            FROM telegram_chats WHERE id = NEW.telegram_chat_id;

            SELECT user_id INTO repo_owner
            FROM github_repositories WHERE id = NEW.github_repository_id;

            IF chat_owner IS DISTINCT FROM repo_owner THEN
                RAISE EXCEPTION
                    'Telegram chat % and GitHub repository % belong to different users',
                    NEW.telegram_chat_id, NEW.github_repository_id
                    USING ERRCODE = 'check_violation';
            END IF;

            RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER subscriptions_check_owner
        BEFORE INSERT OR UPDATE OF telegram_chat_id, github_repository_id
        ON subscriptions
        FOR EACH ROW EXECUTE FUNCTION check_subscription_owner()
        """
    )

    # Subscribes a user's chat to a repository for the given events in one
    # transaction: finds or creates the chat and the repository, creates or
    # updates the subscription and replaces its set of events.
    # p_repo_url must already be normalized (see github_urls.normalize_repo_url).
    op.execute(
        """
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
    )
    # Procedures are executable by PUBLIC by default: only the API may subscribe
    op.execute(f"REVOKE ALL ON PROCEDURE {SUBSCRIBE_SIGNATURE} FROM PUBLIC")
    op.execute(
        f"GRANT EXECUTE ON PROCEDURE {SUBSCRIBE_SIGNATURE} "
        f"TO {settings.postgres_api_user}"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"DROP PROCEDURE {SUBSCRIBE_SIGNATURE}")
    op.execute("DROP TRIGGER subscriptions_check_owner ON subscriptions")
    op.execute("DROP FUNCTION check_subscription_owner()")
