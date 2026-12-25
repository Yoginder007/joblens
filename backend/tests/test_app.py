"""What holds for every endpoint: headers, size limits, errors, settings, logs."""
import logging
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app.core import database
from app.core.config import Settings
from app.core.logging import configure_logging
from app.main import app

SITE = {"Origin": "http://localhost:3000"}


def test_every_reply_has_security_headers(client, guest):
    for path in ("/api/health", "/api/nothing-here", "/api/candidates/me"):
        headers = client.get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
    assert client.get("/api/candidates/me", headers=guest()).headers["Cache-Control"] == "no-store"


def test_a_crash_is_still_readable_for_the_site(client, monkeypatch):
    def broken(self, *args):
        raise RuntimeError("secret internals")

    monkeypatch.setattr("app.domains.candidates.repository.CandidateRepository.get_by_token", broken)
    reply = client.get("/api/candidates/me", headers={"Authorization": "Bearer x", **SITE})
    assert reply.status_code == 500
    assert reply.headers["access-control-allow-origin"] == SITE["Origin"]
    assert "secret" not in reply.text


def test_large_requests_are_refused(client):
    reply = client.post("/api/candidates", json={"email": "a@example.com", "full_name": "x" * 2_000_000})
    assert reply.status_code == 413


def test_admin_endpoints_are_not_advertised(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/jobs/search" in paths
    assert not [p for p in paths if "ingest" in p or "maintenance" in p or "scraper" in p or "totals" in p]


def test_admin_key_with_odd_letters_is_just_wrong(client):
    assert client.get("/api/ingest/status", headers={"X-API-Key": "clé".encode("latin-1")}).status_code == 401


@pytest.mark.parametrize("key", ["", "x", "change-me-in-production", "a" * 31])
@pytest.mark.parametrize("environment", ["staging", "production"])
def test_server_does_not_start_with_a_weak_admin_key(environment, key):
    with pytest.raises(ValueError, match="SCRAPER_API_KEY"):
        Settings(ENVIRONMENT=environment, SCRAPER_API_KEY=key, DATABASE_URL="sqlite://")
    Settings(ENVIRONMENT=environment, SCRAPER_API_KEY="a" * 32, DATABASE_URL="sqlite://")


def test_database_password_may_contain_any_character():
    url = make_url(Settings(DATABASE_URL=None, DB_PASSWORD="p@ss/w:rd%#").database_url)
    assert (url.password, url.host) == ("p@ss/w:rd%#", "postgres")


def test_example_settings_are_complete_and_work(monkeypatch):
    example = Path(__file__).parent.parent / ".env.example"
    named = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", example.read_text(encoding="utf-8"), re.MULTILINE))
    set_elsewhere = {"APP_NAME", "APP_VERSION", "RENDER", "RENDER_GIT_COMMIT", "RENDER_EXTERNAL_URL"}
    assert named == set(Settings.model_fields) - set_elsewhere

    for name in named:
        monkeypatch.delenv(name, raising=False)
    copied = Settings(_env_file=example)
    assert (copied.DB_NAME, copied.auto_refresh, copied.APIFY_MAX_USD) == ("job_matching_db", False, 1.0)


def test_old_local_database_is_named_instead_of_failing_later(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE candidates (id CHAR(36), api_token_hash VARCHAR(64) NOT NULL)"))
    monkeypatch.setattr(database, "_engine", engine)
    with pytest.raises(RuntimeError, match=r"old\.db was made by an older version"):
        database.init_db()
    engine.dispose()


def test_addresses_of_outside_calls_are_not_logged():
    configure_logging()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


@pytest.mark.parametrize("start", [
    "import app.main",  # the server
    # A separate worker loads only what its task needs.
    "from app.core.database import SessionLocal; from app.domains.ingestion.service import latest; latest(SessionLocal())",
])
def test_each_process_can_start_on_its_own(start):
    """The tests have loaded everything already, so here a missing import wouldn't show."""
    run = subprocess.run(
        [sys.executable, "-c", start], cwd=Path(__file__).parent.parent, capture_output=True, text=True, timeout=60
    )
    assert run.returncode == 0, run.stderr[-2000:]


def test_startup_and_shutdown_run(monkeypatch):
    started = threading.Event()
    monkeypatch.setattr("app.domains.ingestion.service.catch_up", started.set)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "healthy"
        assert started.wait(5)
