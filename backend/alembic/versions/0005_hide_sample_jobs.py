"""hide the hand-written sample jobs

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25

The old ``curated`` provider shipped a few hand-written entries that linked to
career home pages, and every refresh marked them as still open. The provider is
gone; this hides the rows it left behind. They are deactivated, not deleted, so
saved matches that point at them stay valid.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SAMPLE_ROWS = "source_id LIKE '%-CUR-%' OR source_id = 'UBER-138096'"


def upgrade() -> None:
    op.execute(f"UPDATE jobs SET is_active = false WHERE {_SAMPLE_ROWS}")


def downgrade() -> None:
    op.execute(f"UPDATE jobs SET is_active = true WHERE {_SAMPLE_ROWS}")
