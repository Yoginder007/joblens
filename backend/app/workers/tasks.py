"""What runs outside a request: started by the API, or by the timetable in schedules.py."""
import uuid

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ConflictError
from app.workers.celery_app import celery_app


@celery_app.task(name="process_resume")
def process_resume(resume_id: str) -> None:
    from app.domains.resumes.service import process

    process(uuid.UUID(resume_id))


@celery_app.task(name="refresh_jobs")
def refresh_jobs(run_id: str | None = None) -> None:
    """A refresh that the API has noted down, or without an id the daily one."""
    from app.domains.ingestion import service
    from app.domains.ingestion.portals import portals_by_tier

    if run_id is None:
        with SessionLocal() as db:
            try:
                run, _ = service.begin(db, portals_by_tier("free"), "free")
            except ConflictError:
                return  # somebody has started one already
            run_id = str(run.id)
    service.refresh(uuid.UUID(run_id))


@celery_app.task(name="send_alerts")
def send_alerts() -> dict:
    from app.domains.subscriptions.service import SubscriptionService

    with SessionLocal() as db:
        return {"email": "on" if get_settings().email_enabled else "off", **SubscriptionService(db).run_due()}
