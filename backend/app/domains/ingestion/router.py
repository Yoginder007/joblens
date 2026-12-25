import logging

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import browse_limiter
from app.core.security import verify_api_key
from app.domains.ingestion.schemas import (
    IngestRequest,
    IngestResponse,
    IngestResult,
    PortalInfo,
    ScraperWebhookPayload,
    WebhookResponse,
)
from app.domains.ingestion.scrapers import available_portals
from app.domains.ingestion.service import (
    INGEST_STATUS,
    REEMBED_STATUS,
    IngestionService,
    ingest_all,
    reembed_all,
)

logger = logging.getLogger(__name__)
# A few hundred jobs with their full descriptions.
MAX_WEBHOOK_BYTES = 10 * 1024 * 1024

router = APIRouter(prefix="/api", tags=["Jobs"])
# Everything here needs the admin key and is left out of the public API docs.
admin_router = APIRouter(
    prefix="/api", tags=["Admin"], dependencies=[Depends(verify_api_key)], include_in_schema=False
)


@admin_router.post("/scraper-webhook", response_model=WebhookResponse, max_body_size=MAX_WEBHOOK_BYTES)
def scraper_webhook(payload: ScraperWebhookPayload, db: Session = Depends(get_db)):
    inserted, updated = IngestionService(db).ingest(payload.source, payload.jobs)
    return WebhookResponse(
        status="accepted", inserted=inserted, updated=updated,
        total_received=len(payload.jobs),
    )


@router.get("/portals", response_model=list[PortalInfo], dependencies=[Depends(browse_limiter)])
def list_portals():
    """Directory of configured career portals (for the home page + search filter)."""
    return available_portals()


@admin_router.post("/ingest", response_model=IngestResponse)
def ingest_portals(payload: IngestRequest, background: BackgroundTasks):
    """Fetch + upsert jobs for the selected companies (all configured if empty).

    ``background=true`` schedules the run and returns immediately (a full
    refresh can exceed the free-tier proxy timeout) — poll
    ``GET /api/ingest/status``. Otherwise runs synchronously and returns
    per-company results. Each company's jobs are stored with
    ``source = company`` so the UI can group by portal.
    """
    if payload.background:
        if INGEST_STATUS.get("state") == "running":
            return IngestResponse(status="already-running", results=[], total_inserted=0, total_updated=0)
        background.add_task(ingest_all, payload.companies or None, payload.tier, payload.force)
        return IngestResponse(status="started", results=[], total_inserted=0, total_updated=0)

    out = ingest_all(payload.companies or None, payload.tier, payload.force)
    return IngestResponse(
        status="ok",
        results=[IngestResult(**r) for r in out["results"]],
        total_inserted=out["total_inserted"],
        total_updated=out["total_updated"],
    )


@admin_router.get("/ingest/status")
def ingest_status():
    return INGEST_STATUS


# ── Scheduled maintenance (driven by GitHub Actions cron on the free tier,
#    where no Celery beat process runs) ─────────────────────────────────────

@admin_router.post("/maintenance/stale")
def maintenance_stale(days: int = 30):
    """Deactivate jobs not seen by any scrape in the last ``days`` days."""
    from app.workers.tasks import deactivate_stale_jobs

    return deactivate_stale_jobs(days)


@admin_router.post("/maintenance/alerts")
def maintenance_alerts(frequency: str = "daily"):
    """Run all active subscriptions for the given frequency (daily/weekly)."""
    from app.workers.tasks import run_subscriptions

    return run_subscriptions(frequency)


@admin_router.post("/maintenance/backfill-roles")
def maintenance_backfill_roles():
    """(Re)classify every job's role_category with the current taxonomy and
    deactivate non-engineering rows (INGEST_TECH_ONLY). Run once after
    deploying a taxonomy change — the free tier has no shell for the script.
    """
    from app.domains.ingestion.service import backfill_roles

    return backfill_roles()


@admin_router.post("/reembed", status_code=202)
def trigger_reembed(background: BackgroundTasks):
    """Regenerate all vectors with the current embedding provider.

    Run once after switching EMBEDDING_PROVIDER (vectors from different
    providers are incompatible). Long-running, so it executes as a background
    task — poll ``GET /api/reembed/status`` for progress.
    """
    if REEMBED_STATUS.get("state") == "running":
        return {"status": "already-running", **REEMBED_STATUS}
    background.add_task(reembed_all)
    return {"status": "started"}


@admin_router.get("/reembed/status")
def reembed_status():
    return REEMBED_STATUS
