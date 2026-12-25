"""
Celery tasks. Each opens its own session via ``SessionLocal`` (Celery runs
outside the request lifecycle, so there is no FastAPI-managed session).
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="process_resume")
def process_resume(resume_id: str) -> None:
    from app.domains.resumes.service import process

    process(uuid.UUID(resume_id))


@celery_app.task(bind=True, name="generate_job_embedding", max_retries=3, default_retry_delay=10)
def generate_job_embedding(self, job_id: str) -> dict:
    from app.domains.jobs.models import Job
    from app.services.embedding import embed_job

    db = SessionLocal()
    try:
        job = db.get(Job, uuid.UUID(job_id))
        if job is None:
            return {"status": "error", "detail": "Job not found"}
        job.embedding = embed_job(job.title, job.description or "", job.technical_skills or [])
        db.commit()
        return {"status": "success", "job_id": job_id}
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("generate_job_embedding failed for %s", job_id)
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task(name="send_alerts")
def send_alerts() -> dict:
    from app.core.config import get_settings
    from app.domains.subscriptions.service import SubscriptionService

    with SessionLocal() as db:
        return {"email": "on" if get_settings().email_enabled else "off", **SubscriptionService(db).run_due()}


@celery_app.task(name="deactivate_stale_jobs")
def deactivate_stale_jobs(days_threshold: int = 30) -> dict:
    from sqlalchemy import func, update

    from app.domains.jobs.models import Job

    db = SessionLocal()
    try:
        # Stale = no scrape has RETURNED the posting in the window (last_seen_at),
        # not "first scraped long ago" — re-ingested live jobs stay active.
        cutoff = datetime.now(timezone.utc) - timedelta(days=days_threshold)
        result = db.execute(
            update(Job)
            .where(
                Job.is_active.is_(True),
                func.coalesce(Job.last_seen_at, Job.scraped_at) < cutoff,
            )
            .values(is_active=False)
        )
        db.commit()
        return {"status": "success", "deactivated": result.rowcount}
    finally:
        db.close()
