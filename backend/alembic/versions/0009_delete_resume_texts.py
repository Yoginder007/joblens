"""delete the stored texts of old résumés

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-26

Until 25 December 2026 every résumé was saved with its full text. Nothing reads these
texts any more, and they are personal data, so they go. The accounts stay, and so does
what was found in the texts: skills, years and the vector.
"""
import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    db = op.get_bind()
    deleted = db.execute(sa.text(
        "UPDATE resumes SET raw_text = NULL WHERE raw_text IS NOT NULL AND created_at < '2026-12-25 00:00+05:30'"
    )).rowcount
    left = db.execute(sa.text("SELECT count(*) FROM resumes WHERE raw_text IS NOT NULL")).scalar_one()
    logging.getLogger("alembic.0009").info("Deleted the stored text of %d resumes, %d left", deleted, left)


def downgrade() -> None:
    """Nothing: deleted texts can't be brought back."""
