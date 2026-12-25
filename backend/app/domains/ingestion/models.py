import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import GUID, JSONType


class ScrapeRun(Base):
    """One refresh of the job list. Kept in the database, so a restart doesn't lose it."""

    __tablename__ = "scrape_runs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tier: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # free | paid | all | chosen
    companies: Mapped[list[str]] = mapped_column(JSONType, default=list)
    # True once a source that costs money was asked: the next one has to wait.
    paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    state: Mapped[str] = mapped_column(String(10), nullable=False, server_default="done")  # running | done | failed
    # What each source brought: {source, found, inserted, updated, closed, skipped, problem}
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list, server_default="[]")

    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    # Moves on while the refresh is alive. A server that restarts can't say goodbye.
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # The lock: there can't be two running ones.
        Index(
            "uq_scrape_run_running", "state", unique=True,
            postgresql_where=text("state = 'running'"), sqlite_where=text("state = 'running'"),
        ),
    )
