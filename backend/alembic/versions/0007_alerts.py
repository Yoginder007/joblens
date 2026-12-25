"""alerts: the full filters, confirmed addresses, a secret for each alert

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-25

- ``subscriptions.filters`` now holds the same names as the search. Alerts from
  before used ``title_keyword`` and a single ``location``.
- ``subscriptions.frequency``: "instant" was offered, but nothing ever ran it.
- ``subscriptions.secret`` stops an alert from the link in its emails and signs
  webhook calls. The default also serves rows that the previous version inserts
  while this one starts.
- ``candidates.email_confirmed_at``: alerts only go to an address after its owner
  has clicked the link we sent there.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# 64 random hex digits, a new value for every row.
_NEW_SECRET = "replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')"


def upgrade() -> None:
    op.add_column("candidates", sa.Column("email_confirmed_at", sa.DateTime(timezone=True)))
    op.add_column(
        "subscriptions",
        sa.Column("secret", sa.String(64), nullable=False, server_default=sa.text(_NEW_SECRET)),
    )
    op.execute("UPDATE subscriptions SET frequency = 'daily' WHERE frequency = 'instant'")
    op.execute(
        "UPDATE subscriptions SET filters = jsonb_strip_nulls(jsonb_build_object("
        "  'q', nullif(trim(filters->>'title_keyword'), ''),"
        "  'location', CASE WHEN trim(filters->>'location') <> '' THEN jsonb_build_array(filters->'location') END,"
        "  'work_model', nullif(trim(filters->>'work_model'), ''),"
        "  'sources', nullif(filters->'sources', '[]'::jsonb)"
        "))"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE subscriptions SET filters = jsonb_build_object("
        "  'title_keyword', filters->'q', 'location', filters->'location'->0,"
        "  'work_model', filters->'work_model', 'sources', coalesce(filters->'sources', '[]'::jsonb))"
    )
    op.drop_column("subscriptions", "secret")
    op.drop_column("candidates", "email_confirmed_at")
