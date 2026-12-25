"""Is the server well, and are the jobs fresh?"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.domains.health import service
from app.domains.ingestion.models import ScrapeRun
from app.domains.ingestion.portals import PORTALS

NOW = datetime.now(timezone.utc)


def test_health(client, add_jobs):
    add_jobs(2, last_seen_at=NOW)
    add_jobs(1, is_active=False)
    body = client.get("/api/health").json()
    assert (body["status"], body["database"], body["active_jobs"], body["outdated_vectors"]) == ("healthy", "connected", 2, 2)
    assert body["last_refreshed_at"][:10] == NOW.date().isoformat()
    assert not set(body) & {"candidates", "ready_resumes"}  # nobody else's business
    assert client.head("/api/health").status_code == 200  # many monitors ask this way


def test_health_without_the_database(client, monkeypatch):
    def down(db):
        raise OperationalError("SELECT 1", {}, Exception("password=secret"))

    monkeypatch.setattr(service, "numbers", down)
    reply = client.get("/api/health")
    assert (reply.status_code, reply.json()["status"], reply.json()["database"]) == (503, "degraded", "unreachable")
    assert "secret" not in reply.text
    assert client.get("/api/alive").json() == {"status": "alive"}  # restarting this server wouldn't help
    assert client.head("/api/alive").status_code == 200


def test_the_numbers_are_kept_for_a_minute(client, add_jobs, monkeypatch):
    assert client.get("/api/health").json()["active_jobs"] == 0
    add_jobs(1)
    assert client.get("/api/health").json()["active_jobs"] == 0
    monkeypatch.setattr(service, "_NUMBERS_FOR_S", -1)
    assert client.get("/api/health").json()["active_jobs"] == 1


def test_the_number_of_people_is_for_the_owner(client, admin, person):
    assert client.get("/api/health/totals").status_code in (401, 422)
    assert client.get("/api/health/totals", headers=admin).json() == {"candidates": 1, "ready_resumes": 1}


@pytest.fixture
def add_run(db):
    """A refresh some days ago, with what it read from each source (None: it failed)."""
    def add(days: float, **read: int | None) -> None:
        results = [
            {"source": source, "read": number or 0, "problem": "HTTP 500" if number is None else None}
            for source, number in read.items()
        ]
        db.add(ScrapeRun(tier="free", state="done", run_at=NOW - timedelta(days=days), results=results))
        db.commit()
    return add


@pytest.fixture
def three_sources(monkeypatch):
    names = ("Okta", "GitLab", "Groww", "LinkedIn")
    monkeypatch.setattr(service, "PORTALS", {name: PORTALS[name] for name in names})


def _catalogue(client) -> tuple[int, str, list[str]]:
    reply = client.get("/api/health/catalogue")
    assert client.head("/api/health/catalogue").status_code == reply.status_code
    return reply.status_code, reply.json()["status"], reply.json()["old_sources"]


def test_fresh_while_most_sources_are_read(client, add_run, three_sources):
    assert _catalogue(client) == (503, "stale", ["GitLab", "Groww", "Okta"])
    add_run(1.9, Okta=5, GitLab=5, Groww=0)  # read, but no openings
    assert _catalogue(client) == (200, "fresh", [])
    add_run(1, Okta=5, GitLab=None, Groww=None)
    assert _catalogue(client) == (200, "fresh", [])  # it failed once


@pytest.mark.parametrize("last_read, expected", [
    ({"Okta": 1, "GitLab": 1, "Groww": 5}, (200, "fresh", ["Groww"])),
    ({"Okta": 1, "GitLab": 3, "Groww": 3}, (503, "stale", ["GitLab", "Groww"])),
    ({"Okta": 1, "GitLab": 1, "Groww": 1, "Uber": 7}, (200, "fresh", [])),  # we no longer read that one
])
def test_old_sources_are_named(client, add_run, three_sources, last_read, expected):
    for source, days in last_read.items():
        add_run(days, **{source: 1})
    assert _catalogue(client) == expected


def test_paid_sources_are_read_weekly(client, add_run, three_sources, monkeypatch):
    monkeypatch.setattr(get_settings(), "APIFY_TOKEN", "token")
    add_run(1, Okta=1, GitLab=1, Groww=1)
    add_run(8, LinkedIn=1)
    assert _catalogue(client) == (200, "fresh", [])
    monkeypatch.setattr(service, "_PAID_FRESH_FOR", timedelta(days=7))
    assert _catalogue(client) == (200, "fresh", ["LinkedIn"])
