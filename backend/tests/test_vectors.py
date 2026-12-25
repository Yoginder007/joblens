"""Keeping vectors up to date, and what their numbers mean."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.domains.jobs.models import Job
from app.domains.matching import vectors
from app.domains.matching.models import VectorScale
from app.domains.resumes.models import Resume
from app.services.embedding import embed_text, vector_key


@pytest.fixture
def asked(monkeypatch):
    """The texts that were turned into vectors."""
    texts = []

    def embed_texts(some, side):
        texts.extend(some)
        return [embed_text(text, side) for text in some]

    monkeypatch.setattr(vectors, "embed_texts", embed_texts)
    return texts


def test_every_open_job_and_resume_gets_its_vector_once(db, add_jobs, person, asked):
    add_jobs(30, description="Build services.")
    add_jobs(1, title="Closed", is_active=False)
    db.execute(update(Resume).values(vector_key="shared-words:old"))
    db.commit()
    assert vectors.count_outdated(db) == 30
    vectors.repair()
    assert vectors.count_outdated(db) == 0
    assert len([text for text in asked if "Build services." in text]) == 30
    assert not [text for text in asked if text.startswith("Closed")]
    assert db.scalar(select(Resume.vector_key)) == vector_key("Python, Django")

    asked.clear()
    vectors.repair()
    assert asked == []


def test_a_changed_text_or_another_model_needs_a_new_vector(db, add_jobs, asked, monkeypatch):
    changed, _ = add_jobs(2)
    vectors.repair()
    db.execute(update(Job).where(Job.id == changed.id).values(text_key="another"))
    db.commit()
    assert vectors.count_outdated(db) == 1

    monkeypatch.setattr(get_settings(), "EMBEDDING_PROVIDER", "sentence-transformers")
    assert vectors.count_outdated(db) == 2


def test_a_failing_service_stops_the_work_until_the_next_time(db, add_jobs, monkeypatch):
    add_jobs(60)
    calls = []

    def sometimes(texts, side):
        calls.append(len(texts))
        if len(calls) == 2:
            raise RuntimeError("quota")
        return [embed_text(text, side) for text in texts]

    monkeypatch.setattr(vectors, "embed_texts", sometimes)
    vectors.repair()
    assert (len(calls), vectors.count_outdated(db)) == (2, 35)  # the finished ones are kept
    vectors.repair()
    assert vectors.count_outdated(db) == 0


def test_a_job_that_changes_meanwhile_stays_outdated(db, add_jobs, monkeypatch):
    job, = add_jobs(1)

    def slow(texts, side):
        if db.get(Job, job.id, populate_existing=True).text_key is None:
            db.execute(update(Job).values(title="New title", text_key="new"))
            db.commit()
        return [embed_text(text, side) for text in texts]

    monkeypatch.setattr(vectors, "embed_texts", slow)
    assert vectors._repair_jobs() == 1
    assert vectors.count_outdated(db) == 1
    vectors.repair()
    db.refresh(job)
    assert job.vector_key == vector_key("New title\nPython\nBuild things.")


def test_the_scale_is_measured_on_our_own_jobs(db, add_jobs):
    assert vectors.scale(db) == (0.0, 1.0)
    add_jobs(25, title="Backend Engineer", technical_skills=["Python", "Kafka"], description="Python and Kafka services.")
    vectors.repair()
    unrelated, ideal = vectors.scale(db)
    assert -0.2 < unrelated < 0.2 < 0.6 < ideal <= 1

    # Not again within a month, even if the jobs change.
    db.execute(update(VectorScale).values(ideal=0.77))
    db.commit()
    vectors.repair()
    db.expire_all()
    assert vectors.scale(db)[1] == 0.77
    db.execute(update(VectorScale).values(measured_at=datetime.now(timezone.utc) - timedelta(days=31)))
    db.commit()
    vectors.repair()
    db.expire_all()
    assert vectors.scale(db)[1] == pytest.approx(ideal)


def test_a_first_guess_for_gemini(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "EMBEDDING_PROVIDER", "gemini")
    assert vectors.scale(db) == (0.45, 0.80)
