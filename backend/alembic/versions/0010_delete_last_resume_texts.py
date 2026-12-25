"""delete the stored texts of the résumés from 25 December, too

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-26

0009 stopped at the start of that day, but the old version still saved texts until 17:20.
None were saved since, so after this the column is empty.
"""
import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    deleted = op.get_bind().execute(sa.text("UPDATE resumes SET raw_text = NULL WHERE raw_text IS NOT NULL")).rowcount
    logging.getLogger("alembic.0010").info("Deleted the stored text of the last %d resumes", deleted)


def downgrade() -> None:
    """Nothing: deleted texts can't be brought back."""
