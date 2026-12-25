"""Keeps the vectors of jobs and résumés up to date, and knows what their numbers mean.

``vector_key`` says which model and which text a vector was made from. When one of them
has changed, the vector is made again: after each refresh, and after a server start.
"""
import logging
import statistics
import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.domains.jobs.models import Job
from app.domains.matching.models import VectorScale
from app.domains.resumes.models import Resume
from app.services.embedding import (
    BATCH_SIZE,
    JOB,
    RESUME,
    cosine_similarity,
    embed_texts,
    job_text,
    model_name,
    resume_text,
    text_key,
    vector_key,
)

logger = logging.getLogger(__name__)

# Gemini's free plan counts what it reads per minute.
_PAUSE_S = 30
_lock = threading.Lock()


# ── Making them ──────────────────────────────────────────────────────────────

def _outdated_jobs() -> list[ColumnElement[bool]]:
    return [
        Job.is_active,
        or_(
            Job.embedding.is_(None), Job.text_key.is_(None), Job.vector_key.is_(None),
            Job.vector_key != f"{model_name()}:" + Job.text_key,
        ),
    ]


def count_outdated(db: Session) -> int:
    return db.scalar(select(func.count(Job.id)).where(*_outdated_jobs())) or 0


def repair() -> None:
    """Make all vectors that are missing or outdated.

    Stops when the service fails. The next refresh or server start goes on from there.
    """
    if not _lock.acquire(blocking=False):
        return  # somebody is at it already
    try:
        while _repair_resumes() or _repair_jobs():
            if get_settings().EMBEDDING_PROVIDER == "gemini":
                time.sleep(_PAUSE_S)
        _measure()
    except Exception:  # noqa: BLE001
        logger.exception("Making vectors stopped")
    finally:
        _lock.release()


def _repair_resumes() -> int:
    """The next few résumés: first, because somebody may be waiting for their matches."""
    with SessionLocal() as db:
        resumes = db.execute(
            select(Resume.id, Resume.parsed_data).where(
                Resume.status == "ready",
                or_(
                    Resume.embedding.is_(None), Resume.vector_key.is_(None),
                    ~Resume.vector_key.startswith(f"{model_name()}:"),
                    Resume.vector_key.endswith(":old"),  # from before December 2026
                ),
            ).limit(BATCH_SIZE)
        ).all()
    if resumes:
        texts = [resume_text(resume.parsed_data or {}) for resume in resumes]
        vectors = embed_texts(texts, RESUME)
        with SessionLocal() as db:
            for resume, text, vector in zip(resumes, texts, vectors, strict=True):
                db.execute(update(Resume).where(Resume.id == resume.id).values(embedding=vector, vector_key=vector_key(text)))
            db.commit()
    return len(resumes)


def _repair_jobs() -> int:
    """The next few jobs: those without any vector first, then the newest."""
    with SessionLocal() as db:
        jobs = db.execute(
            select(Job.id, Job.title, Job.technical_skills, Job.description, Job.text_key).where(*_outdated_jobs())
            .order_by(Job.embedding.isnot(None), func.coalesce(Job.posted_date, Job.scraped_at).desc(), Job.id)
            .limit(BATCH_SIZE)
        ).all()
    if jobs:
        texts = [job_text(job.title, job.technical_skills or [], job.description) for job in jobs]
        vectors = embed_texts(texts, JOB)
        with SessionLocal() as db:
            for job, text, vector in zip(jobs, texts, vectors, strict=True):
                db.execute(
                    update(Job)
                    # Not if a refresh has changed the text in the meantime.
                    .where(Job.id == job.id, Job.text_key.is_not_distinct_from(job.text_key))
                    .values(embedding=vector, text_key=text_key(text), vector_key=vector_key(text))
                )
            db.commit()
    return len(jobs)


# ── What they mean ───────────────────────────────────────────────────────────

# (nothing in common, as good as it gets). Every model has its own numbers: some give
# even a cook and a software job 0.5. Used until we have measured our own.
_FIRST_GUESS = {"gemini": (0.45, 0.80)}
_MEASURE_AGAIN_AFTER = timedelta(days=30)
_JOBS_TO_MEASURE = 40
_OTHER_PROFESSIONS = (
    "Pastry chef\nBaking, cake decoration, chocolate work, kitchen hygiene, menu planning",
    "Registered nurse\nPatient care, wound dressing, medication, night shifts, intensive care",
    "Truck driver\nLong-distance driving, loading, route planning, vehicle checks",
    "Primary school teacher\nLesson planning, reading and writing, class management, parent meetings",
    "Hair stylist\nHaircuts, colouring, styling, advising clients, salon hygiene",
    "Estate agent\nProperty viewings, sales talks, contracts, local housing market",
)


def scale(db: Session) -> tuple[float, float]:
    """(similarity of an unrelated pair, similarity of a perfect one)"""
    measured = db.get(VectorScale, model_name())
    return (measured.unrelated, measured.ideal) if measured else _FIRST_GUESS.get(get_settings().EMBEDDING_PROVIDER, (0.0, 1.0))


def _measure() -> None:
    """Compare a few open jobs with people from other professions, and with somebody whose
    résumé names exactly the job's title and skills."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        recent = select(VectorScale.model).where(
            VectorScale.model == model_name(), VectorScale.measured_at > now - _MEASURE_AGAIN_AFTER
        )
        if db.scalar(recent):
            return
        jobs = db.execute(
            select(Job.title, Job.technical_skills, Job.embedding).where(Job.is_active, Job.embedding.isnot(None))
            .order_by(func.random()).limit(_JOBS_TO_MEASURE)
        ).all()
    if len(jobs) < _JOBS_TO_MEASURE / 2:
        return
    strangers = embed_texts(list(_OTHER_PROFESSIONS), RESUME)
    perfect = embed_texts([f"{job.title}\n{', '.join(job.technical_skills or [])}" for job in jobs], RESUME)
    unrelated = statistics.median(cosine_similarity(one, job.embedding) for one in strangers for job in jobs)
    ideal = statistics.median(cosine_similarity(one, job.embedding) for one, job in zip(perfect, jobs, strict=True))
    logger.info("Similarity with %s: unrelated %.3f, ideal %.3f", model_name(), unrelated, ideal)
    if ideal - unrelated > 0.05:
        with SessionLocal() as db:
            db.merge(VectorScale(model=model_name(), unrelated=unrelated, ideal=ideal, measured_at=now))
            db.commit()
