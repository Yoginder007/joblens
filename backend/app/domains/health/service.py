"""Is the server well, and are the jobs fresh?"""
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.candidates.models import Candidate
from app.domains.health.schemas import CatalogueHealth, Numbers, Totals
from app.domains.ingestion.models import ScrapeRun
from app.domains.ingestion.portals import PORTALS
from app.domains.jobs.models import Job
from app.domains.matching import vectors
from app.domains.resumes.models import Resume

# The sources are read every day, the paid ones every week. Twice missed means that the
# timer has stopped.
_FRESH_FOR = timedelta(days=2)
_PAID_FRESH_FOR = timedelta(days=9)

# Monitors and the site ask often, and every question wakes the database.
_NUMBERS_FOR_S = 60
_numbers: tuple[float, Numbers] | None = None


def numbers(db: Session) -> Numbers:
    global _numbers
    if _numbers is None or time.monotonic() - _numbers[0] > _NUMBERS_FOR_S:
        active_jobs, last_refreshed_at = db.execute(
            select(func.count(Job.id), func.max(Job.last_seen_at)).where(Job.is_active)
        ).one()
        _numbers = time.monotonic(), Numbers(
            active_jobs=active_jobs, last_refreshed_at=_in_utc(last_refreshed_at), outdated_vectors=vectors.count_outdated(db),
        )
    return _numbers[1]


def totals(db: Session) -> Totals:
    return Totals(
        candidates=db.scalar(select(func.count(Candidate.id))),
        ready_resumes=db.scalar(select(func.count(Resume.id)).where(Resume.status == "ready")),
    )


def catalogue(db: Session) -> CatalogueHealth:
    """Fresh while most sources have been read lately. One that is out of order for a few
    days is named, but no reason to wake anybody."""
    now = datetime.now(timezone.utc)
    runs = select(ScrapeRun.run_at, ScrapeRun.results).where(ScrapeRun.run_at > now - _PAID_FRESH_FOR)
    read_at = {
        result["source"]: _in_utc(run_at)
        for run_at, results in db.execute(runs.order_by(ScrapeRun.run_at)).tuples()
        for result in results if result["read"] or not result["problem"]
    }
    sources = [portal for portal in PORTALS.values() if portal.is_set_up]
    old = sorted(
        portal.name for portal in sources
        if portal.name not in read_at or not portal.costs_money and now - read_at[portal.name] > _FRESH_FOR
    )
    return CatalogueHealth(
        status="fresh" if len(old) * 2 < len(sources) else "stale",
        last_refreshed_at=max(read_at.values(), default=None), old_sources=old,
    )


def _in_utc(moment: datetime | None) -> datetime | None:
    return moment.replace(tzinfo=timezone.utc) if moment and moment.tzinfo is None else moment  # SQLite drops it
