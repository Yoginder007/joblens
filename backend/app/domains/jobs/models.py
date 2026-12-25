import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import GUID, JSONType, Vector


class Job(Base):
    """An opening. A fact that its source doesn't state is NULL ("unknown"), never a guess."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    # Where it comes from, and its id there: together they never change.
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    job_url: Mapped[str | None] = mapped_column(String(512))

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    # As the company writes it. ``JobPlace`` has the same in a form that can be searched.
    location: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # The first sentences about the work, for lists.
    summary: Mapped[str | None] = mapped_column(Text)

    # Read from the title and the text (services/job_text.py, roles.py, skills.py).
    role_category: Mapped[str | None] = mapped_column(String(40))
    technical_skills: Mapped[list[str]] = mapped_column(JSONType, default=list)
    required_experience_years: Mapped[int | None] = mapped_column(Integer)
    work_model: Mapped[str | None] = mapped_column(String(20))
    job_type: Mapped[str | None] = mapped_column(String(30))
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    salary_currency: Mapped[str | None] = mapped_column(String(3))

    # For comparing with résumés. ``text_key`` stands for the text as it is now,
    # ``vector_key`` for the model and the text that the vector was made from.
    embedding: Mapped[list[float] | None] = mapped_column(Vector())
    text_key: Mapped[str | None] = mapped_column(String(32))
    vector_key: Mapped[str | None] = mapped_column(String(120))

    posted_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # First time we saw the posting. Stands in for ``posted_date`` when a source gives none.
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Last refresh that still found it. Only says "still open": the cleanup of old jobs
    # and the health check use it, never the "posted within" filters.
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_job_source_id"),
        Index("idx_job_active_scraped", "is_active", "scraped_at"),
        Index("idx_job_work_model", "work_model"),
        Index("idx_job_type", "job_type"),
        Index("idx_job_role_category", "role_category"),
        Index("idx_job_last_seen", "last_seen_at"),
        # The list that everybody sees first: open jobs, newest first.
        Index(
            "idx_job_newest", text("coalesce(posted_date, scraped_at) DESC"), "id",
            postgresql_where=text("is_active"), sqlite_where=text("is_active"),
        ),
    )


class JobPlace(Base):
    """What a job can be found under: each Indian city, "India", "Remote" (services/places.py)."""

    __tablename__ = "job_places"

    job_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    place: Mapped[str] = mapped_column(String(40), primary_key=True, index=True)
