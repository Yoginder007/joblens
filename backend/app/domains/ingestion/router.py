from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ValidationError
from app.core.ratelimit import browse_limiter
from app.core.security import verify_api_key
from app.domains.ingestion import service
from app.domains.ingestion.portals import PORTALS, portals_by_tier
from app.domains.ingestion.schemas import (
    PortalInfo,
    PushedJobs,
    PushedJobsResult,
    RefreshRequest,
    RefreshStarted,
    RefreshStatus,
)
from app.domains.jobs.repository import JobRepository
from app.domains.jobs.service import forget_options
from app.domains.matching import vectors

# A few hundred jobs with their full descriptions.
MAX_WEBHOOK_BYTES = 10 * 1024 * 1024

router = APIRouter(prefix="/api", tags=["Jobs"])
# Everything here needs the admin key and is left out of the public API docs.
admin_router = APIRouter(
    prefix="/api", tags=["Admin"], dependencies=[Depends(verify_api_key)], include_in_schema=False
)


@router.get("/portals", response_model=list[PortalInfo], dependencies=[Depends(browse_limiter)])
def list_portals(db: Session = Depends(get_db)):
    """The sources we read, with their number of open jobs."""
    jobs = JobRepository(db).count_by_source()
    return [
        PortalInfo(
            company=portal.name, careers_url=portal.careers_url, group=portal.group,
            jobs=jobs.get(portal.name, 0), live=portal.name in jobs,
        )
        for portal in PORTALS.values()
    ]


@admin_router.post("/ingest", response_model=RefreshStarted, status_code=202)
def start_refresh(wish: RefreshRequest, response: Response, db: Session = Depends(get_db)):
    """Refresh the jobs in the background; ``GET /api/ingest/status`` shows how far it is.

    409 while another refresh is running.
    """
    if unknown := [name for name in wish.companies if name not in PORTALS]:
        raise ValidationError(f"Unknown sources: {', '.join(unknown)}")
    chosen = [PORTALS[name] for name in dict.fromkeys(wish.companies)]
    run, too_early = service.start(
        db, chosen or portals_by_tier(wish.tier), "chosen" if chosen else wish.tier, wish.force
    )
    if run is None:
        response.status_code = 200
        return RefreshStarted(state="nothing to do", sources=[], too_early=too_early)
    return RefreshStarted(state="running", sources=run.companies, too_early=too_early)


@admin_router.get("/ingest/status", response_model=RefreshStatus)
def refresh_status(db: Session = Depends(get_db)):
    """The latest refresh: how far it is, and what each source brought."""
    run, outdated = service.latest(db), vectors.count_outdated(db)
    if run is None:
        return RefreshStatus(state="never", outdated_vectors=outdated)
    return RefreshStatus(
        state="stopped" if service.is_silent(run) else run.state, tier=run.tier, started_at=run.run_at,
        finished_at=run.finished_at, sources=run.companies, results=run.results, outdated_vectors=outdated,
    )


@admin_router.post("/scraper-webhook", response_model=PushedJobsResult, max_body_size=MAX_WEBHOOK_BYTES)
def receive_jobs(pushed: PushedJobs, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Jobs from a scraper that isn't part of JobLens."""
    saved = service.save_jobs(db, pushed.source, pushed.jobs, datetime.now(timezone.utc))
    forget_options()
    background.add_task(vectors.repair)
    return PushedJobsResult(
        total_received=len(pushed.jobs), found=saved["found"], inserted=saved["inserted"], updated=saved["updated"]
    )


@admin_router.post("/maintenance/alerts")
def maintenance_alerts():
    """Send the daily and weekly job alerts that are due. Repeating the call is safe."""
    from app.workers.tasks import send_alerts

    return send_alerts()
