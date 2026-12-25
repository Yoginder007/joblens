"""The refresh: from asking the sources to jobs that can be found, and closed ones that can't."""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.domains.candidates.models import Candidate
from app.domains.ingestion import service
from app.domains.ingestion.models import ScrapeRun
from app.domains.ingestion.portals import PORTALS
from app.domains.ingestion.scrapers import Reading, Refused, SourceError
from app.domains.jobs.models import Job, JobPlace
from app.domains.jobs.schemas import JobCreate

NOW = datetime.now(timezone.utc)


def _job(n: int = 1, **changes) -> JobCreate:
    return JobCreate(**{
        "source_id": f"X-{n}", "title": f"Backend Engineer {n}", "company": "Okta", "job_url": f"https://jobs.example/{n}",
        "location": "Bangalore, India", "description": f"<p>Build API number {n} in Python and Go services. 4+ years of experience.</p>",
        **changes,
    })


@pytest.fixture
def sources(monkeypatch):
    """What each source answers: a reading, a list of its jobs, or an error."""
    answers = {}

    def read(portal):
        answer = answers.get(portal.name, SourceError(f"{portal.name}: HTTP 500"))
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, Reading) else Reading(jobs=answer, complete=portal.is_board)

    monkeypatch.setattr(service, "read", read)
    return answers


@pytest.fixture
def refresh(db, sources):
    """Refresh the sources that have an answer; returns what each of them brought."""
    def go(*names, force=False) -> dict[str, dict]:
        run, _ = service.begin(db, [PORTALS[name] for name in names or sources], "free", force)
        service.refresh(run.id)
        db.expire_all()
        assert run.state != "running" and run.finished_at
        return {result["source"]: result for result in run.results}
    return go


@pytest.fixture
def guests(db):
    """Counts the guests. At first there is one, whose visit is over."""
    db.add(Candidate(email="guest@example.com", full_name="Guest", created_at=NOW - timedelta(days=31)))
    db.commit()
    return lambda: db.scalar(select(func.count(Candidate.id)))


def _open(db) -> list[str]:
    return sorted(db.scalars(select(Job.source_id).where(Job.is_active)))


# ── What is saved ────────────────────────────────────────────────────────────

def test_a_new_job_with_everything_we_read_from_it(db, sources, refresh):
    posted = datetime(2026, 9, 16, tzinfo=timezone.utc)
    sources["Okta"] = [_job(work_model="Hybrid", job_type="Full-time", posted_date=posted)]
    result = refresh()["Okta"]
    assert {name: result[name] for name in ("read", "found", "inserted", "updated", "closed", "skipped", "problem")} == {
        "read": 1, "found": 1, "inserted": 1, "updated": 0, "closed": 0, "skipped": 0, "problem": None,
    }
    job = db.scalar(select(Job))
    assert (job.source, job.role_category, job.required_experience_years) == ("Okta", "Backend", 4)
    assert (job.work_model, job.job_type, job.technical_skills) == ("hybrid", "full-time", ["REST", "Python", "Go"][1:])
    assert job.description == job.summary == "Build API number 1 in Python and Go services. 4+ years of experience."
    assert sorted(db.scalars(select(JobPlace.place))) == ["Bengaluru", "India"]
    assert job.embedding is not None and job.vector_key.endswith(job.text_key)  # made right afterwards


def test_what_a_posting_does_not_say_stays_empty(db, sources, refresh):
    sources["Okta"] = [_job(title="Engineer", description="We are nice people.")]
    refresh()
    job = db.scalar(select(Job))
    assert (job.required_experience_years, job.work_model, job.job_type, job.salary_min, job.posted_date) == (None,) * 5
    assert job.technical_skills == []


def test_a_known_job_is_brought_up_to_date(db, sources, refresh):
    posted = datetime(2026, 9, 16, tzinfo=timezone.utc)
    sources["Okta"] = [_job(posted_date=posted)]
    refresh()
    job = db.scalar(select(Job))
    first_seen, job.last_seen_at, job.is_active = job.scraped_at, NOW - timedelta(days=10), False
    db.commit()

    sources["Okta"] = [_job(title="Data Engineer", location="Pune")]  # and without its date
    assert refresh()["Okta"]["updated"] == 1
    job = db.scalar(select(Job))
    assert (job.title, job.role_category, job.is_active) == ("Data Engineer", "Data", True)
    assert job.posted_date.date() == posted.date()  # the one we know is kept
    assert job.scraped_at == first_seen
    assert job.last_seen_at.replace(tzinfo=timezone.utc) > NOW - timedelta(minutes=1)
    assert sorted(db.scalars(select(JobPlace.place))) == ["India", "Pune"]
    assert job.vector_key.endswith(job.text_key)  # a new text, so a new vector


def test_only_engineering_jobs_in_india_are_kept(db, sources, refresh, monkeypatch):
    sources["GitLab"] = [
        _job(1), _job(2, title="Account Executive"), _job(3, location="Remote, US"), _job(4, location="Remote"), _job(5, location=None),
    ]
    assert (refresh()["GitLab"]["read"], _open(db)) == (5, ["X-1"])
    monkeypatch.setattr(get_settings(), "INGEST_TECH_ONLY", False)
    refresh()
    assert _open(db) == ["X-1", "X-2"]


def test_search_engines_do_not_repeat_companies_that_we_read_ourselves(db, sources, refresh, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADZUNA_APP_ID", "id")
    monkeypatch.setattr(get_settings(), "ADZUNA_APP_KEY", "key")
    companies = [
        "Zoho", "Amazon", "Amazon Development Centre (India) Private Limited", "Amazon.com", "OKTA India Pvt. Ltd.", "Elastic Run",
    ]
    sources["Adzuna"] = [_job(n, company=company, title=f"Engineer {n}", location=None) for n, company in enumerate(companies)]
    refresh()
    assert sorted(db.scalars(select(Job.company))) == ["Elastic Run", "Zoho"]


def test_the_same_opening_posted_several_times_is_one_job(db, sources, refresh):
    same = {"title": "Backend Engineer", "description": "Build it.", "company": "Okta"}
    sources["Okta"] = [
        _job(1, **same, posted_date=NOW - timedelta(days=9)), _job(2, **same, posted_date=NOW - timedelta(days=1)),
        _job(3, **same, posted_date=NOW - timedelta(days=1)), _job(4, **{**same, "description": "Test it."}),
        _job(5, **same, location="Pune"),
    ]
    for _ in range(2):  # and the same one wins every day
        refresh()
        assert _open(db) == ["X-3", "X-4", "X-5"]


def test_of_very_many_jobs_the_newest_are_kept(db, sources, refresh, monkeypatch):
    monkeypatch.setattr(service, "_MOST_PER_BOARD", 3)
    sources["Okta"] = [_job(n, posted_date=NOW - timedelta(days=n)) for n in range(1, 6)]
    refresh()
    assert _open(db) == ["X-1", "X-2", "X-3"]
    sources["Okta"] = [_job(n, posted_date=NOW - timedelta(days=n)) for n in range(5)]
    assert refresh()["Okta"]["closed"] == 0  # it may still be there, further down the list
    assert _open(db) == ["X-0", "X-1", "X-2", "X-3"]


# ── What is closed ───────────────────────────────────────────────────────────

def test_a_job_that_left_its_board_is_closed_at_once(db, sources, refresh):
    sources["Okta"] = [_job(1), _job(2)]
    sources["GitLab"] = [_job(3)]
    refresh()
    sources["Okta"] = [_job(2)]
    sources["GitLab"] = SourceError("GitLab: HTTP 500")
    results = refresh()
    assert results["Okta"]["closed"] == 1
    assert (results["GitLab"]["read"], results["GitLab"]["problem"]) == (0, "GitLab: HTTP 500")
    assert _open(db) == ["X-2", "X-3"]  # nothing is closed because a source doesn't answer


@pytest.mark.parametrize("reading", [
    Reading(complete=True), Reading(jobs=[_job(1)], complete=True, skipped=1), Reading(jobs=[_job(1)], problem="page 2 failed"),
])
def test_a_reading_that_is_empty_or_not_complete_closes_nothing(db, sources, refresh, reading):
    sources["Amazon"] = [_job(1), _job(2)]
    refresh()
    sources["Amazon"] = reading
    refresh()
    assert _open(db) == ["X-1", "X-2"]


def test_search_engine_jobs_close_after_a_month_or_when_posted_anew(db, sources, refresh, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADZUNA_APP_ID", "id")
    monkeypatch.setattr(get_settings(), "ADZUNA_APP_KEY", "key")
    same = {"company": "Zoho", "title": "Backend Engineer", "description": "Build it."}
    sources["Adzuna"] = [_job(1, company="Zoho"), _job(2, company="Zoho"), _job(3, **same)]
    refresh()
    db.execute(update(Job).where(Job.source_id == "X-1").values(last_seen_at=NOW - timedelta(days=31)))
    db.commit()
    sources["Adzuna"] = [_job(4, **same)]
    assert refresh()["Adzuna"]["closed"] == 1
    assert _open(db) == ["X-2", "X-4"]


def test_jobs_that_no_source_showed_today_follow_todays_rules(db, sources, refresh, add_jobs):
    long_ago = NOW - timedelta(days=5)
    stale, = add_jobs(
        1, source="LinkedIn", source_id="L-1", title="SRE", location="Gurgaon", last_seen_at=long_ago, technical_skills=["old name"],
        description="You know k8s. 3+ years of experience.", required_experience_years=None, role_category=None, work_model="hybrid",
    )
    add_jobs(1, source="LinkedIn", source_id="L-2", title="Sales Manager", last_seen_at=long_ago)
    add_jobs(1, source="Groww", source_id="G-1", location="London", last_seen_at=long_ago)  # its board fails today
    sources["Okta"] = [_job(1)]
    refresh()
    assert _open(db) == ["L-1", "X-1"]
    db.refresh(stale)
    assert (stale.technical_skills, stale.required_experience_years, stale.role_category) == (["Kubernetes"], 3, "DevOps / SRE")
    assert stale.work_model == "hybrid"
    places = select(JobPlace.place).where(JobPlace.job_id == stale.id)
    assert sorted(db.scalars(places)) == ["Gurugram", "India"]


# ── The run ──────────────────────────────────────────────────────────────────

def test_one_source_that_breaks_does_not_harm_the_others(db, sources, refresh, monkeypatch):
    sources["Okta"] = [_job(1)]
    sources["GitLab"] = [_job(2)]
    sources["Twilio"] = SourceError("Twilio: HTTP 404")
    real = service.save_jobs

    def save(db, source, *args, **options):
        if source == "GitLab":
            raise RuntimeError("secret internals")
        return real(db, source, *args, **options)

    monkeypatch.setattr(service, "save_jobs", save)
    results = refresh()
    assert results["GitLab"]["problem"] == "GitLab: RuntimeError"
    assert results["Twilio"]["problem"] == "Twilio: HTTP 404"
    assert _open(db) == ["X-1"]
    assert service.latest(db).state == "done"


def test_a_refresh_that_reads_nothing_has_failed_and_closes_nothing(db, sources, refresh, add_jobs):
    add_jobs(1, source_id="old", last_seen_at=NOW - timedelta(days=99))
    refresh("Okta", "GitLab")
    assert service.latest(db).state == "failed"
    assert _open(db) == ["old"]


def test_only_one_refresh_at_a_time(db, sources):
    okta = [PORTALS["Okta"]]
    run, _ = service.begin(db, okta, "free")
    with pytest.raises(ConflictError, match="running already"):
        service.begin(db, okta, "free")

    # One whose server was stopped doesn't stand in the way for long.
    db.execute(update(ScrapeRun).values(heartbeat_at=NOW - timedelta(minutes=4)))
    db.commit()
    db.refresh(run)
    assert service.is_silent(run)
    second, _ = service.begin(db, okta, "free")
    db.refresh(run)
    assert (run.state, second.state) == ("failed", "running")


def test_a_task_that_is_delivered_twice_runs_once(db, sources):
    sources["Okta"] = [_job(1)]
    run, _ = service.begin(db, [PORTALS["Okta"]], "free")
    service.refresh(run.id)
    sources["Okta"] = [_job(2)]
    service.refresh(run.id)
    service.refresh(uuid.uuid4())
    assert _open(db) == ["X-1"]


@pytest.fixture
def paid(monkeypatch):
    monkeypatch.setattr(get_settings(), "APIFY_TOKEN", "token")


def test_paid_searches_are_a_week_apart(db, sources, refresh, paid):
    sources.update({"LinkedIn": [_job(1, company="Zoho")], "Indeed": Refused("Indeed: HTTP 402")})
    assert refresh()["LinkedIn"]["found"] == 1
    portals = [PORTALS[name] for name in ("Okta", "LinkedIn", "Indeed")]
    assert service.begin(db, portals[1:], "paid") == (None, ["LinkedIn", "Indeed"])
    run, too_early = service.begin(db, portals, "all")
    assert (run.companies, run.paid, too_early) == (["Okta"], False, ["LinkedIn", "Indeed"])
    db.execute(update(ScrapeRun).values(state="done"))
    db.commit()

    forced, _ = service.begin(db, portals[1:], "paid", force=True)
    assert forced.paid
    db.delete(forced)
    # The timer may be some hours early, so six days are enough.
    db.execute(update(ScrapeRun).values(run_at=NOW - timedelta(days=6, minutes=1)))
    db.commit()
    assert service.begin(db, portals[1:], "paid")[0]


def test_a_refused_search_costs_nothing_and_may_be_repeated(db, sources, refresh, paid):
    sources.update({"LinkedIn": Refused("LinkedIn: HTTP 402"), "Indeed": Refused("Indeed: HTTP 402")})
    refresh()
    assert not service.latest(db).paid
    sources["LinkedIn"] = SourceError("LinkedIn: ReadTimeout")  # it may be running
    refresh()
    assert service.latest(db).paid


def test_a_server_that_stops_in_the_middle_of_a_paid_search_has_paid(db, paid):
    run, _ = service.begin(db, [PORTALS["LinkedIn"]], "paid")
    assert run.paid


def test_every_refresh_deletes_old_guest_visits(sources, refresh, guests):
    assert guests() == 1
    refresh("Okta")  # which gives no answer
    assert guests() == 0


# ── After a server start ─────────────────────────────────────────────────────

@pytest.fixture
def started(monkeypatch):
    """The ids of the refreshes that were carried out."""
    runs = []
    monkeypatch.setattr(service, "refresh", runs.append)
    monkeypatch.setattr(get_settings(), "AUTO_REFRESH", True)
    return runs


def test_an_overdue_refresh_is_made_up_for(db, started):
    service.catch_up(0)
    run = service.latest(db)
    assert (started, run.tier, run.paid) == ([run.id], "free", False)
    assert "Okta" in run.companies and "LinkedIn" not in run.companies


@pytest.mark.parametrize("run, expected", [
    ({"state": "done", "run_at": NOW - timedelta(days=1)}, 0),
    ({"state": "done", "run_at": NOW - timedelta(days=3)}, 1),
    ({"state": "failed", "run_at": NOW - timedelta(minutes=30)}, 0),  # it may be what stopped the server
    ({"state": "failed", "run_at": NOW - timedelta(hours=2)}, 1),
    ({"state": "running", "run_at": NOW - timedelta(hours=2), "heartbeat_at": NOW}, 0),  # on another server
    ({"state": "done", "run_at": NOW, "tier": "paid"}, 1),
])
def test_when_a_refresh_is_overdue(db, started, run, expected):
    db.add(ScrapeRun(**{"tier": "free", **run}))
    db.commit()
    service.catch_up(0)
    assert len(started) == expected


def test_otherwise_the_start_only_tidies_up(db, started, add_jobs, guests, monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTO_REFRESH", None)  # its value on a developer's computer
    job, = add_jobs(1)
    service.catch_up(0)
    db.refresh(job)
    assert started == [] and job.vector_key and guests() == 0


# ── The endpoints ────────────────────────────────────────────────────────────

@pytest.fixture
def at_once(monkeypatch):
    """Refreshes run at once instead of in the background."""
    def thread(target, args, **_):
        return SimpleNamespace(start=lambda: target(*args))

    monkeypatch.setattr(service, "threading", SimpleNamespace(Thread=thread))


def test_starting_a_refresh_and_following_it(client, db, admin, sources, at_once):
    assert client.get("/api/ingest/status", headers=admin).json() == {
        "state": "never", "tier": None, "started_at": None, "finished_at": None, "sources": [], "results": [], "outdated_vectors": 0,
    }
    sources.update({"Okta": [_job(1)], "GitLab": SourceError("GitLab: HTTP 404")})
    reply = client.post("/api/ingest", json={"companies": ["Okta", "GitLab", "Okta"]}, headers=admin)
    assert (reply.status_code, reply.json()) == (202, {"state": "running", "sources": ["Okta", "GitLab"], "too_early": []})
    status = client.get("/api/ingest/status", headers=admin).json()
    assert (status["state"], status["tier"], len(status["results"]), status["outdated_vectors"]) == ("done", "chosen", 2, 0)

    now = datetime.now(timezone.utc)  # the refresh above is younger than NOW
    db.add(ScrapeRun(tier="free", state="running", run_at=now, heartbeat_at=now))
    db.commit()
    assert client.post("/api/ingest", json={}, headers=admin).status_code == 409
    db.execute(update(ScrapeRun).where(ScrapeRun.state == "running").values(heartbeat_at=NOW - timedelta(minutes=9)))
    db.commit()
    assert client.get("/api/ingest/status", headers=admin).json()["state"] == "stopped"


def test_a_refresh_never_costs_money_by_accident(client, admin, sources, at_once, paid, db):
    client.post("/api/ingest", json={}, headers=admin)
    assert not set(service.latest(db).companies) & {"LinkedIn", "Indeed"}


def test_nothing_to_do_and_unknown_sources(client, admin):
    reply = client.post("/api/ingest", json={"tier": "paid"}, headers=admin)  # no token is set
    assert (reply.status_code, reply.json()["state"]) == (200, "nothing to do")
    reply = client.post("/api/ingest", json={"companies": ["Okta", "Nobody"]}, headers=admin)
    assert (reply.status_code, reply.json()["detail"]) == (422, "Unknown sources: Nobody")


def test_admin_endpoints_need_the_key(client):
    for method, path in (("post", "ingest"), ("get", "ingest/status"), ("post", "scraper-webhook"), ("post", "maintenance/alerts")):
        for headers in ({}, {"X-API-Key": "wrong"}):
            assert client.request(method, f"/api/{path}", headers=headers).status_code in (401, 422)


def test_jobs_from_another_scraper(client, admin, db):
    jobs = [_job(1).model_dump(mode="json"), _job(2, title="Sales Manager").model_dump(mode="json")]
    push = {"source": " My scraper ", "jobs": jobs}
    reply = client.post("/api/scraper-webhook", json=push, headers=admin)
    assert reply.json() == {"status": "accepted", "total_received": 2, "found": 1, "inserted": 1, "updated": 0}
    assert client.post("/api/scraper-webhook", json=push, headers=admin).json()["updated"] == 1
    job = db.scalar(select(Job))
    assert job.source == "My scraper" and job.vector_key
    assert client.get("/api/jobs/search?location=bengaluru").json()["total"] == 1


@pytest.mark.parametrize("change", [
    {"job_url": "javascript:alert(1)"}, {"job_url": None}, {"title": " "}, {"title": "x" * 256}, {"salary_min": -5}, {"source_id": ""},
])
def test_pushed_jobs_are_checked(client, admin, change):
    job = {**_job(1).model_dump(mode="json"), **change}
    assert client.post("/api/scraper-webhook", json={"source": "S", "jobs": [job]}, headers=admin).status_code == 422
