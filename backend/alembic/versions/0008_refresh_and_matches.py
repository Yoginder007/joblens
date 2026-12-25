"""places to search by, what is unknown stays empty, refreshes with a record, vectors with a key

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-25

- ``job_places``: every place a job can be found under, in one spelling.
- ``jobs``: a summary for lists, the currency of the pay, and which text and model a
  vector was made from. "on-site" was written into every job that didn't say how it is
  done, so those become empty. The next refresh reads them again.
- ``scrape_runs`` becomes the lock and the report of each refresh. Only one can run.
- ``vector_scales``: what the similarities of a text model mean.
- The two vector indexes go: matches compare with every job that fits the filters, so
  they were never used, but cost time with every change.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("summary", sa.Text()))
    op.add_column("jobs", sa.Column("salary_currency", sa.String(3)))
    op.add_column("jobs", sa.Column("text_key", sa.String(32)))
    op.add_column("jobs", sa.Column("vector_key", sa.String(120)))
    op.add_column("resumes", sa.Column("vector_key", sa.String(120)))
    for name in ("work_model", "job_type", "required_experience_years"):
        op.alter_column("jobs", name, server_default=None)  # what a posting doesn't say stays empty
    op.execute("UPDATE jobs SET work_model = NULL WHERE work_model = 'on-site'")
    op.execute("UPDATE subscriptions SET filters = filters - 'industry'")
    op.execute(
        "CREATE INDEX idx_job_newest ON jobs (coalesce(posted_date, scraped_at) DESC, id) WHERE is_active"
    )
    op.drop_index("idx_job_embedding_hnsw", table_name="jobs")
    op.drop_index("idx_resume_embedding_hnsw", table_name="resumes")

    op.create_table(
        "job_places",
        sa.Column(
            "job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("place", sa.String(40), primary_key=True),
    )
    op.create_index("ix_job_places_place", "job_places", ["place"])

    op.add_column("scrape_runs", sa.Column("paid", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("scrape_runs", sa.Column("state", sa.String(10), nullable=False, server_default="done"))
    op.add_column("scrape_runs", sa.Column("results", postgresql.JSONB(), nullable=False, server_default="[]"))
    op.add_column("scrape_runs", sa.Column("heartbeat_at", sa.DateTime(timezone=True)))
    op.add_column("scrape_runs", sa.Column("finished_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE scrape_runs SET paid = (tier = 'paid'), finished_at = run_at")
    op.create_index(
        "uq_scrape_run_running", "scrape_runs", ["state"], unique=True, postgresql_where=sa.text("state = 'running'")
    )

    op.create_table(
        "vector_scales",
        sa.Column("model", sa.String(80), primary_key=True),
        sa.Column("unrelated", sa.Float(), nullable=False),
        sa.Column("ideal", sa.Float(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    _carry_over()


def _carry_over() -> None:
    """The search by place works at once, and old vectors stay in use until they are renewed."""
    db = op.get_bind()
    jobs = db.execute(sa.text("SELECT id, location, work_model FROM jobs WHERE is_active")).all()
    if jobs:
        from app.services.places import places_of

        places = [{"job": id_, "place": place} for id_, location, model in jobs for place in places_of(location, model)]
        if places:
            db.execute(sa.text("INSERT INTO job_places (job_id, place) VALUES (:job, :place)"), places)
    from app.services.embedding import model_name

    for table in ("jobs", "resumes"):
        db.execute(sa.text(f"UPDATE {table} SET vector_key = :key WHERE embedding IS NOT NULL"), {"key": f"{model_name()}:old"})


def downgrade() -> None:
    op.drop_table("vector_scales")
    op.drop_index("uq_scrape_run_running", table_name="scrape_runs")
    for name in ("finished_at", "heartbeat_at", "results", "state", "paid"):
        op.drop_column("scrape_runs", name)
    op.drop_table("job_places")
    for table, index in (("jobs", "idx_job_embedding_hnsw"), ("resumes", "idx_resume_embedding_hnsw")):
        op.execute(
            f"CREATE INDEX {index} ON {table} USING hnsw (embedding vector_cosine_ops) WITH (m = 24, ef_construction = 200)"
        )
    op.drop_index("idx_job_newest", table_name="jobs")
    op.alter_column("jobs", "required_experience_years", server_default="0")
    op.alter_column("jobs", "job_type", server_default="full-time")
    op.alter_column("jobs", "work_model", server_default="on-site")
    op.drop_column("resumes", "vector_key")
    for name in ("vector_key", "text_key", "salary_currency", "summary"):
        op.drop_column("jobs", name)
