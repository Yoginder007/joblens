"""scripts/maintenance.py, which GitHub runs every day, against the real endpoints."""
import importlib.util
import io
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest

from app.core.config import get_settings
from app.domains.ingestion import service
from app.domains.ingestion.models import ScrapeRun
from app.domains.ingestion.scrapers import Reading, SourceError
from app.domains.jobs.schemas import JobCreate


@pytest.fixture
def script(client, monkeypatch, tmp_path):
    """The script, connected to our own server. ``down`` says how many calls fail first."""
    path = Path(__file__).parent.parent.parent / "scripts" / "maintenance.py"
    spec = importlib.util.spec_from_file_location("maintenance", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.down = 0
    module.waited = []
    clock = iter(range(0, 10**6))

    def urlopen(request, timeout):
        if module.down:
            module.down -= 1
            raise URLError("no route")
        if isinstance(request, str):
            request = module.Request(request)
        reply = client.request(
            request.get_method(), request.full_url.removeprefix("https://api.example"), content=request.data,
            headers=dict(request.header_items()),
        )
        if reply.status_code >= 400:
            raise HTTPError(request.full_url, reply.status_code, reply.text, None, None)
        body = io.BytesIO(reply.content)
        body.status = reply.status_code
        return body

    monkeypatch.setattr(module, "urlopen", urlopen)
    monkeypatch.setattr(module, "time", SimpleNamespace(sleep=module.waited.append, monotonic=lambda: next(clock)))
    monkeypatch.setenv("API", "https://api.example")
    monkeypatch.setenv("SCRAPER_API_KEY", get_settings().SCRAPER_API_KEY)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    module.summary = tmp_path / "summary.md"
    return module


@pytest.fixture
def sources(monkeypatch):
    """What each source answers. All others have a single job."""
    answers = {}

    def read(portal):
        job = JobCreate(
            source_id=portal.name, title=f"Engineer at {portal.name}", company=portal.name, location="Pune, India",
            job_url="https://jobs.example/1", description="Python",
        )
        answer = answers.get(portal.name, Reading(jobs=[job], complete=True))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def thread(target, args, **_):
        return SimpleNamespace(start=lambda: target(*args))

    monkeypatch.setattr(service, "read", read)
    monkeypatch.setattr(service, "threading", SimpleNamespace(Thread=thread))
    return answers


def test_a_refresh(script, sources, capsys):
    script.down = 3  # still asleep
    assert script.main("refresh") == 0
    assert script.waited == [15, 15, 15]
    printed = capsys.readouterr().out
    assert "| Okta | 1 | 1 | 1 | 0 | 0 |  |" in printed and "::" not in printed
    assert "| Okta |" in script.summary.read_text(encoding="utf-8")


def test_problems_are_named_and_end_with_an_error(script, sources, capsys):
    sources.update({
        "Okta": SourceError("Okta: HTTP 404"), "GitLab": Reading(complete=True),
        "Amazon": Reading(jobs=[], skipped=3, problem="Amazon: HTTP 500"),
    })
    assert script.main("refresh") == 1
    printed = capsys.readouterr().out
    assert "::error::Sources that couldn't be read: Okta\n" in printed
    assert "::warning::Sources that were read only partly: Amazon\n" in printed
    assert "::warning::Sources without a matching job: GitLab\n" in printed


def test_paid_searches_need_their_token_and_a_week(script, sources, capsys, monkeypatch):
    assert script.main("paid") == 0
    assert "No source is set up" in capsys.readouterr().out
    monkeypatch.setattr(get_settings(), "APIFY_TOKEN", "token")
    assert script.main("paid") == 0
    assert "| LinkedIn | 1 | 1 |" in capsys.readouterr().out
    assert script.main("paid") == 0
    assert "::notice::Nothing to do. Searched less than a week ago: LinkedIn, Indeed" in capsys.readouterr().out


@pytest.mark.parametrize("tier, started", [("free", 0), ("chosen", 1)])
def test_it_waits_for_a_refresh_that_is_running_already(script, sources, db, capsys, tier, started):
    now = datetime.now(timezone.utc)
    db.add(ScrapeRun(tier=tier, companies=["Okta"], state="running", run_at=now, heartbeat_at=now))
    db.commit()

    def finish(_):
        db.query(ScrapeRun).filter_by(state="running").update({"state": "done"})
        db.commit()

    script.time.sleep = finish
    assert script.main("refresh") == 0
    assert db.query(ScrapeRun).count() == 1 + started


def test_a_server_that_stops_in_the_middle_is_an_error(script, sources, monkeypatch, capsys):
    monkeypatch.setattr(service, "refresh", lambda run_id: None)
    monkeypatch.setattr(service, "is_silent", lambda run: True)
    assert script.main("refresh") == 1
    assert "::error::The refresh didn't finish: stopped" in capsys.readouterr().out


def test_a_wrong_key_and_a_server_that_is_down(script, monkeypatch, capsys):
    monkeypatch.setenv("SCRAPER_API_KEY", "wrong")
    assert script.main("refresh") == script.main("alerts") == 1
    assert capsys.readouterr().out.count("HTTP 401") == 2
    script.down = 99
    assert script.main("refresh") == 1
    assert "::error::The server doesn't wake up" in capsys.readouterr().out


def test_alerts(script, capsys, monkeypatch):
    assert script.main("alerts") == 0
    assert "::notice::Email alerts are switched off" in capsys.readouterr().out
    monkeypatch.setattr("app.domains.subscriptions.service.SubscriptionService.run_due", lambda self: {
        "sent": 2, "failed": 1, "nothing_new": 0,
    })
    assert script.main("alerts") == 1
    assert "::error::Some alerts couldn't be sent" in capsys.readouterr().out
