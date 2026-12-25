from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Numbers(BaseModel):
    active_jobs: int
    last_refreshed_at: datetime | None
    # Open jobs that still wait for a new vector. Until then the skills decide.
    outdated_vectors: int


class Health(BaseModel):
    """``GET /api/health``"""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    commit: str | None
    database: Literal["connected", "unreachable"]
    email_alerts: bool
    active_jobs: int | None = None
    last_refreshed_at: datetime | None = None
    outdated_vectors: int | None = None


class Totals(BaseModel):
    candidates: int
    ready_resumes: int


class CatalogueHealth(BaseModel):
    """``GET /api/health/catalogue``"""

    status: Literal["fresh", "stale"]
    last_refreshed_at: datetime | None
    old_sources: list[str]
