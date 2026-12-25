"""logins in their own table; an email is only unique for accounts

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25

- ``logins``: one row per signed-in browser, with an end date. Today's logins
  move over, so nobody is signed out.
- ``candidates.email``: trimmed and in lower case. It used to be unique for
  everybody, which made each guest visit reuse the record of whoever had typed
  that email before. Now only accounts (rows with a password) need their own.
- ``candidates.api_token_hash`` is no longer used. It stays, empty for new rows,
  because the previous version still reads it while this one starts.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "logins",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidates.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_logins_token_hash"),
    )
    op.create_index("ix_logins_candidate_id", "logins", ["candidate_id"])
    op.execute(
        "INSERT INTO logins (id, candidate_id, token_hash, expires_at) "
        "SELECT gen_random_uuid(), id, api_token_hash, now() + interval '30 days' FROM candidates "
        "ON CONFLICT (token_hash) DO NOTHING"
    )
    op.alter_column("candidates", "api_token_hash", existing_type=sa.String(64), nullable=True)

    op.drop_index("ix_candidates_email", table_name="candidates")
    op.create_index("ix_candidates_email", "candidates", ["email"])
    # Two accounts could share one address in different spellings. The one used
    # last keeps it; the older one is marked, not deleted.
    op.execute(
        "UPDATE candidates AS older SET email = left('replaced-' || older.id || '-' || older.email, 255) "
        "WHERE older.password_hash IS NOT NULL AND EXISTS ("
        "  SELECT 1 FROM candidates AS newer WHERE newer.password_hash IS NOT NULL"
        "  AND lower(trim(newer.email)) = lower(trim(older.email))"
        "  AND (newer.updated_at, newer.id) > (older.updated_at, older.id))"
    )
    op.execute("UPDATE candidates SET email = lower(trim(email)) WHERE email <> lower(trim(email))")
    op.create_index(
        "uq_candidates_account_email", "candidates", ["email"], unique=True,
        postgresql_where=sa.text("password_hash IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_candidates_account_email", table_name="candidates")
    # The email index stays non-unique: guests may share an address by now.
    op.execute(
        "UPDATE candidates SET api_token_hash = coalesce("
        "  (SELECT token_hash FROM logins WHERE candidate_id = candidates.id ORDER BY created_at DESC LIMIT 1),"
        "  md5(random()::text)) WHERE api_token_hash IS NULL"
    )
    op.alter_column("candidates", "api_token_hash", existing_type=sa.String(64), nullable=False)
    op.drop_index("ix_logins_candidate_id", table_name="logins")
    op.drop_table("logins")
