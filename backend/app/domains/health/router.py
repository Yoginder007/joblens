import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.domains.candidates.models import Candidate
from app.domains.jobs.models import Job
from app.domains.resumes.models import Resume

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Health"])

# The catalogue refreshes daily; two missed days means the schedule has stopped.
STALE_AFTER = timedelta(days=2)


def last_refreshed_at(db: Session) -> datetime | None:
    """When a refresh last confirmed any open job."""
    latest = db.scalar(select(func.max(Job.last_seen_at)).where(Job.is_active.is_(True)))
    if latest is not None and latest.tzinfo is None:  # SQLite drops the time zone
        latest = latest.replace(tzinfo=timezone.utc)
    return latest


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    db_ok = False
    stats: dict[str, int | datetime | None] = {}
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        stats = {
            "active_jobs": db.scalar(
                select(func.count()).select_from(Job).where(Job.is_active.is_(True))
            ),
            "candidates": db.scalar(select(func.count()).select_from(Candidate)),
            "ready_resumes": db.scalar(
                select(func.count()).select_from(Resume).where(Resume.status == "ready")
            ),
            "last_refreshed_at": last_refreshed_at(db),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("DB health check failed: %s", exc)

    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "commit": settings.RENDER_GIT_COMMIT[:7] or None,
        "database": "connected" if db_ok else "unreachable",
        "email_alerts": settings.email_enabled,
        **stats,
    }


@router.get("/health/catalogue")
@router.head("/health/catalogue", include_in_schema=False)
def catalogue_check(response: Response, db: Session = Depends(get_db)):
    """200 while jobs are being refreshed, 503 once they are over two days old.

    Meant for an outside uptime monitor: GitHub switches scheduled workflows off
    in a quiet repository, and a stopped workflow can't report itself.
    """
    latest = last_refreshed_at(db)
    fresh = latest is not None and datetime.now(timezone.utc) - latest <= STALE_AFTER
    if not fresh:
        response.status_code = 503
    return {"status": "fresh" if fresh else "stale", "last_refreshed_at": latest}
