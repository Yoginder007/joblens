"""Shared test setup.

Tests run on a throwaway SQLite file. With TEST_DATABASE_URL set they run on that
Postgres instead (CI does both), and the real migrations build its tables.
"""
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="joblens-tests-")
_POSTGRES = os.environ.get("TEST_DATABASE_URL")

# Set before the app is imported. The blank keys keep paid and outside services
# off even if they are set in the developer's shell.
os.environ.update({
    "ENVIRONMENT": "local",
    "DATABASE_URL": _POSTGRES or f"sqlite:///{_TMP}/test.db",
    "UPLOAD_DIR": f"{_TMP}/uploads",
    "EMBEDDING_PROVIDER": "deterministic",
    "RESUME_PARSER": "regex",
    "CELERY_TASK_ALWAYS_EAGER": "true",
    "RATE_LIMIT_ENABLED": "false",
    **dict.fromkeys(("APIFY_TOKEN", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "GOOGLE_API_KEY", "SMTP_HOST"), ""),
})

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import make_url, select  # noqa: E402

import app.db.base  # noqa: E402,F401  (registers all models)
from app.core.config import Settings, get_settings  # noqa: E402

Settings.model_config["env_file"] = None  # never read the real keys in backend/.env

from app.core import ratelimit  # noqa: E402
from app.core.database import Base, SessionLocal, get_engine, init_db  # noqa: E402
from app.domains.candidates.models import Candidate  # noqa: E402
from app.domains.health import service as health  # noqa: E402
from app.domains.jobs.models import Job, JobPlace  # noqa: E402
from app.domains.jobs.service import forget_options  # noqa: E402
from app.domains.resumes.models import Resume  # noqa: E402
from app.main import app as api  # noqa: E402
from app.services.embedding import RESUME, embed_text, vector_key  # noqa: E402
from app.services.places import places_of  # noqa: E402
from tests.mailserver import MailServer  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    if _POSTGRES:
        # The tests empty every table, so never let them near a real database.
        assert make_url(_POSTGRES).host in ("localhost", "127.0.0.1"), "TEST_DATABASE_URL must be a local database"
        from alembic import command
        from alembic.config import Config

        root = Path(__file__).parent.parent
        config = Config(str(root / "alembic.ini"))
        config.set_main_option("script_location", str(root / "alembic"))
        command.upgrade(config, "head")
    else:
        init_db()
    yield
    get_engine().dispose()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture
def db():
    """A session on an empty database."""
    with SessionLocal() as session:
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()
        forget_options()
        health._numbers = None
        yield session


@pytest.fixture
def client(db):
    return TestClient(api)


@pytest.fixture
def add_jobs(db):
    """Store open jobs; whatever isn't given gets a plain default.

    ``text``: what their vectors are made from. Without it they have none.
    """
    def add(count: int = 1, text: str | None = None, **values) -> list[Job]:
        if text:
            values |= {"embedding": embed_text(text), "vector_key": vector_key(text)}
        jobs = [
            Job(**{
                "title": f"Backend Engineer {n}", "company": "Acme", "description": "Build things.",
                "technical_skills": ["Python"], "location": "Pune, India", "source": "Acme",
                "source_id": uuid.uuid4().hex, "job_url": f"https://jobs.example/{n}", "work_model": "remote",
                "role_category": "Backend", "scraped_at": datetime.now(timezone.utc) + timedelta(seconds=1),
                **values,
            })
            for n in range(count)
        ]
        db.add_all(jobs)
        db.flush()
        db.add_all(
            JobPlace(job_id=job.id, place=place) for job in jobs for place in places_of(job.location, job.work_model)
        )
        db.commit()
        return jobs
    return add


@pytest.fixture
def person(db, guest):
    """A guest with a finished résumé (Python and Django, 5 years): (login header, résumé id)."""
    me = guest("asha@example.com", "Asha")
    resume = Resume(
        candidate_id=db.scalar(select(Candidate.id)), file_name="cv.pdf", file_path="", status="ready",
        parsed_data={"total_years_experience": 5, "technical_skills": [{"skills": ["Python", "Django"]}]},
        embedding=embed_text("python", RESUME), vector_key=vector_key("python"),
    )
    db.add(resume)
    db.commit()
    return me, str(resume.id)


@pytest.fixture
def limits_on(monkeypatch):
    """Switch the request limits on, with every counter at zero."""
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", True)
    for limiter in vars(ratelimit).values():
        if isinstance(limiter, ratelimit.RateLimiter):
            limiter._hits.clear()


@pytest.fixture
def admin():
    return {"X-API-Key": get_settings().SCRAPER_API_KEY}


@pytest.fixture
def guest(client):
    """Start a guest visit; returns the header that proves it."""
    def start(email: str = "guest@example.com", name: str = "Guest") -> dict[str, str]:
        reply = client.post("/api/candidates", json={"email": email, "full_name": name})
        assert reply.status_code == 201, reply.text
        return {"Authorization": f"Bearer {reply.json()['access_token']}"}
    return start


@pytest.fixture
def inbox(monkeypatch):
    """Switches email on, with a server that keeps what it receives."""
    with MailServer() as server:
        for name, value in {
            "SMTP_HOST": "127.0.0.1", "SMTP_PORT": server.port, "SMTP_USE_TLS": False,
            "SMTP_FROM": "JobLens <alerts@joblens.example>", "SITE_URL": "https://site.example",
            "RENDER_EXTERNAL_URL": "https://api.example",
        }.items():
            monkeypatch.setattr(get_settings(), name, value)
        ratelimit.mails_per_address._hits.clear()
        yield server
