"""drop the tables and columns that nothing uses

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-26

- ``job_matches``: scores of the old version. Matches are worked out when somebody asks.
- ``job_boards``: an old list of sources. Today they are in the code (``portals.py``).
- ``candidates.api_token_hash``: moved to ``logins`` in 0006.
- ``resumes.raw_text``: empty since 0010.
- ``jobs``: the industry, rating and size of a company were never known, and
  ``is_remote`` only repeats ``work_model``.
- ``scrape_runs``: the old counters. The report of a refresh is in ``results``.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("candidates", sa.Column("api_token_hash", sa.String(64))),
    ("resumes", sa.Column("raw_text", sa.Text())),
    ("jobs", sa.Column("is_remote", sa.Boolean(), server_default=sa.false())),
    ("jobs", sa.Column("industry", sa.String(100))),
    ("jobs", sa.Column("company_rating", sa.Numeric(3, 2))),
    ("jobs", sa.Column("company_size", sa.String(50))),
    ("scrape_runs", sa.Column("returned", sa.Integer(), server_default="0")),
    ("scrape_runs", sa.Column("inserted", sa.Integer(), server_default="0")),
    ("scrape_runs", sa.Column("updated", sa.Integer(), server_default="0")),
]


def upgrade() -> None:
    op.drop_table("job_matches")
    op.drop_table("job_boards")
    for table, column in _COLUMNS:
        op.drop_column(table, column.name)  # an index on it goes, too


def downgrade() -> None:
    """The tables and columns come back, but not what was in them."""
    for table, column in _COLUMNS:
        op.add_column(table, column)
    op.create_index("idx_job_industry", "jobs", ["industry"])

    def uuid(name: str, *more, **options) -> sa.Column:
        return sa.Column(name, postgresql.UUID(as_uuid=True), *more, **options)

    def time(name: str) -> sa.Column:
        return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"))

    op.create_table(
        "job_boards",
        uuid("id", primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("logo_url", sa.String(512)),
        sa.Column("category", sa.String(50), server_default="general"),
        sa.Column("is_premium", sa.Boolean(), server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true()),
        time("created_at"),
        sa.UniqueConstraint("name", name="uq_job_board_name"),
    )
    op.create_table(
        "job_matches",
        uuid("id", primary_key=True),
        uuid("resume_id", sa.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False),
        uuid("job_id", sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("hard_filter_passed", sa.Boolean(), nullable=False),
        sa.Column("semantic_similarity", sa.Numeric(5, 2)),
        sa.Column("skill_match_percentage", sa.Numeric(5, 2)),
        sa.Column("matched_skills", postgresql.JSONB()),
        sa.Column("reasoning", sa.Text()),
        time("created_at"),
        time("updated_at"),
        sa.UniqueConstraint("resume_id", "job_id", name="uq_resume_job_match"),
    )
    op.create_index("ix_job_matches_resume_id", "job_matches", ["resume_id"])
    op.create_index("ix_job_matches_job_id", "job_matches", ["job_id"])
    op.create_index("idx_match_resume_score", "job_matches", ["resume_id", "match_score"])
