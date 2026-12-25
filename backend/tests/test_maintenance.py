"""Integration tests for the scheduled-maintenance endpoints (X-API-Key gated)."""
def test_stale_requires_api_key(client):
    assert client.post("/api/maintenance/stale").status_code in (401, 422)
    assert client.post("/api/maintenance/stale", headers={"X-API-Key": "wrong"}).status_code == 401


def test_stale_runs_and_reports(client, admin):
    r = client.post("/api/maintenance/stale?days=30", headers=admin)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert "deactivated" in body


def test_alerts_runs_for_each_frequency(client, admin):
    for freq in ("daily", "weekly"):
        r = client.post(f"/api/maintenance/alerts?frequency={freq}", headers=admin)
        assert r.status_code == 200
        assert r.json()["status"] == "success"


def test_ingest_status_gated_and_idle(client, admin):
    assert client.get("/api/ingest/status").status_code in (401, 422)
    r = client.get("/api/ingest/status", headers=admin)
    assert r.status_code == 200
    assert "state" in r.json()


def test_paid_scrape_weekly_guard(db):
    """A paid (Apify) run within 7 days of the last one is skipped; force overrides."""
    from datetime import datetime, timezone

    from app.domains.ingestion.models import ScrapeRun
    from app.domains.ingestion.service import ingest_all

    db.add(ScrapeRun(tier="paid", companies=["LinkedIn"], returned=10,
                     inserted=10, updated=0, run_at=datetime.now(timezone.utc)))
    db.commit()

    # Recent paid run → the paid tier is skipped entirely (no cost incurred).
    out = ingest_all(tier="paid")
    assert set(out["skipped_paid"]) == {"LinkedIn", "Indeed"}
    assert out["total_inserted"] == 0

    # force=True bypasses the guard (actors are token-disabled in tests → 0 jobs).
    out2 = ingest_all(tier="paid", force=True)
    assert out2["skipped_paid"] == []


def test_ingest_names_failed_and_empty_sources(db, monkeypatch):
    from app.domains.ingestion import scrapers
    from app.domains.ingestion.service import INGEST_STATUS, ingest_all

    def fake(company):
        if company == "Groww":
            raise scrapers.SourceError("Groww: HTTP 404")
        return []

    monkeypatch.setattr(scrapers, "run_scraper_for_company", fake)
    out = ingest_all(companies=["Groww", "CRED"])
    assert INGEST_STATUS["state"] == "done"
    assert INGEST_STATUS["failed"] == ["Groww"]
    assert INGEST_STATUS["empty"] == ["CRED"]
    assert out["results"][0]["error"] == "Groww: HTTP 404"


def test_catalogue_check_turns_503_when_refresh_stops(client, db):
    from datetime import datetime, timedelta, timezone

    from app.domains.jobs.models import Job

    assert client.get("/api/health/catalogue").status_code == 503  # nothing loaded yet

    now = datetime.now(timezone.utc)
    job = Job(title="SRE", company="Acme", description="x", source="Acme",
              source_id="H-1", last_seen_at=now - timedelta(hours=20))
    db.add(job)
    db.commit()
    ok = client.get("/api/health/catalogue")
    assert (ok.status_code, ok.json()["status"]) == (200, "fresh")
    assert client.head("/api/health/catalogue").status_code == 200
    assert client.get("/api/health").json()["last_refreshed_at"]

    job.last_seen_at = now - timedelta(days=3)
    db.commit()
    stale = client.get("/api/health/catalogue")
    assert (stale.status_code, stale.json()["status"]) == (503, "stale")
