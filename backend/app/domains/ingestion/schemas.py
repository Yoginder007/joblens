from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.domains.ingestion.portals import Tier
from app.domains.ingestion.service import MOST_AT_ONCE
from app.domains.jobs.schemas import JobCreate


class PushedJobs(BaseModel):
    """``POST /api/scraper-webhook``"""

    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    jobs: Annotated[list[JobCreate], Field(max_length=MOST_AT_ONCE)]


class PushedJobsResult(BaseModel):
    status: str = "accepted"
    total_received: int
    found: int  # those that are engineering jobs, each once
    inserted: int
    updated: int


class PortalInfo(BaseModel):
    company: str
    careers_url: str
    group: Literal["india", "global", "aggregator"]
    jobs: int  # open ones
    live: bool  # has open jobs


class RefreshRequest(BaseModel):
    """``POST /api/ingest``"""

    # Only these sources, whatever ``tier`` says.
    companies: list[str] = []
    # "paid" and "all" include LinkedIn and Indeed, which cost money for every search.
    tier: Tier = "free"
    # Search the paid ones again although less than a week has passed.
    force: bool = False


class RefreshStarted(BaseModel):
    state: Literal["running", "nothing to do"]
    sources: list[str]
    # Paid sources that were searched less than a week ago.
    too_early: list[str]


class SourceResult(BaseModel):
    source: str
    read: int  # what the source sent
    found: int  # what we kept of it
    inserted: int
    updated: int
    closed: int
    skipped: int  # records we couldn't use
    problem: str | None


class RefreshStatus(BaseModel):
    """``GET /api/ingest/status``"""

    # "stopped": its server was restarted in the middle.
    state: Literal["never", "running", "done", "failed", "stopped"]
    tier: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    sources: list[str] = []
    results: list[SourceResult] = []
    outdated_vectors: int
