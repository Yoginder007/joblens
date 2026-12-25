"""Reading each kind of source, with a small internet of our own."""
import json
from urllib.parse import urlsplit

import httpx
import pytest

from app.core.config import get_settings
from app.domains.ingestion import scrapers
from app.domains.ingestion.portals import PORTALS, portals_by_tier
from app.domains.ingestion.scrapers import Refused, SourceError, read


@pytest.fixture
def web(monkeypatch):
    """Answers for addresses: data, a status code, or a function of the request's options."""
    class Web(dict):
        calls: list = []

    pages = Web()
    pages.calls = []

    def request(method, url, **options):
        assert options.pop("timeout")
        pages.calls.append((method, url, options))
        answer = next((page for part, page in pages.items() if part in url), 404)
        if callable(answer):
            answer = answer(options)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer)
        return httpx.Response(200, content=answer if isinstance(answer, bytes) else json.dumps(answer))

    monkeypatch.setattr(scrapers.httpx, "request", request)
    monkeypatch.setattr(scrapers.time, "sleep", lambda s: None)
    return pages


def _greenhouse_job(**changes) -> dict:
    return {
        "id": 1, "title": "SRE", "content": "&lt;p&gt;Run it.&lt;/p&gt;", "first_published": "2026-09-16T09:11:57-04:00",
        "absolute_url": "https://www.okta.com/careers/1?gh_jid=1", "location": {"name": "Pune, India"}, "offices": [],
        "metadata": None, **changes,
    }


# ── The list of sources ──────────────────────────────────────────────────────

def test_every_portal_has_a_reader_and_a_page_for_people():
    assert {portal.reader for portal in PORTALS.values()} == set(scrapers._READERS)
    for portal in PORTALS.values():
        assert urlsplit(portal.careers_url).scheme == "https"
        assert bool(portal.board) == (portal.reader in ("greenhouse", "lever"))


def test_only_linkedin_and_indeed_cost_money():
    assert {portal.name for portal in portals_by_tier("paid")} == {"LinkedIn", "Indeed"}
    free = {portal.name for portal in portals_by_tier("free")}
    assert {"Adzuna", "CRED", "Okta", "Amazon"} <= free
    assert len(portals_by_tier("all")) == len(free) + 2


# ── Company boards ───────────────────────────────────────────────────────────

def test_greenhouse(web):
    web["boards/okta/jobs"] = {"jobs": [_greenhouse_job(metadata=[{"name": "Employment Type", "value": "Full-time"}])]}
    reading = read(PORTALS["Okta"])
    job, = reading.jobs
    assert (job.source_id, job.title, job.company) == ("GH-okta-1", "SRE", "Okta")
    assert (job.location, job.job_type, job.posted_date.isoformat()) == ("Pune, India", "Full-time", "2026-09-16T13:11:57+00:00")
    assert reading.complete and not reading.skipped and not reading.problem


@pytest.mark.parametrize("place, offices, text, location", [
    ("In-Office", ["Remote India"], "About us\nAvailable Locations: Bengaluru / Mumbai", "Bengaluru, Mumbai, India"),
    ("Hybrid", ["Remote India"], "No place in the text", "India"),
    ("N/A", ["India Locations"], "Office location: Gurgaon", "Gurugram, India"),
    ("London", ["United Kingdom"], "Location: Bengaluru", "London"),
    ("Remote", [None], "", "Remote"),
])
def test_greenhouse_boards_that_hide_the_place(web, place, offices, text, location):
    web["boards/cloudflare/jobs"] = {"jobs": [
        _greenhouse_job(location={"name": place}, offices=[{"name": name} for name in offices], content=f"<p>{text}</p>")
    ]}
    job, = read(PORTALS["Cloudflare"]).jobs
    assert (job.location, job.work_model) == (location, place)


def test_lever(web):
    web["postings/paytm"] = [{
        "id": "abc", "text": "Backend Engineer", "createdAt": 1757916149833, "description": "<div>Join us.</div>",
        "lists": [{"text": "What you need", "content": "<li>4+ years of Java</li><li>Kafka</li>"}],
        "additional": "<div>We are an equal employer.</div>", "hostedUrl": "https://jobs.lever.co/paytm/abc",
        "categories": {"location": "Noida", "allLocations": ["Noida", "Bangalore"], "commitment": "Permanent"},
        "workplaceType": "hybrid",
    }]
    job, = read(PORTALS["Paytm"]).jobs
    assert (job.source_id, job.location, job.work_model, job.job_type) == ("LV-paytm-abc", "Noida; Bangalore", "hybrid", "Permanent")
    assert scrapers.strip_html(job.description).split("\n") == [
        "Join us.", "", "What you need", "", "• 4+ years of Java", "• Kafka", "", "We are an equal employer.",
    ]


def _amazon_job(n: int) -> dict:
    return {
        "id_icims": str(n), "title": "Software Development Engineer", "description": "Build services.",
        "basic_qualifications": "3+ years of Java", "preferred_qualifications": "Kafka", "posted_date": "December 24, 2025",
        "job_path": f"/en/jobs/{n}/sde", "normalized_location": "Bengaluru, Karnataka, IND", "job_schedule_type": "full-time",
    }


def test_amazon_reads_all_pages(web):
    web["amazon.jobs"] = lambda options: {
        "hits": 230, "jobs": [_amazon_job(n) for n in range(options["params"]["offset"], min(options["params"]["offset"] + 100, 230))],
    }
    reading = read(PORTALS["Amazon"])
    assert (len({job.source_id for job in reading.jobs}), reading.complete, reading.problem) == (230, True, None)
    assert "Basic qualifications" in reading.jobs[0].description and "Kafka" in reading.jobs[0].description
    assert reading.jobs[0].job_url == "https://www.amazon.jobs/en/jobs/0/sde"


def test_amazon_keeps_what_it_has_when_a_later_page_fails(web):
    web["amazon.jobs"] = lambda options: 500 if options["params"]["offset"] else {"hits": 230, "jobs": [_amazon_job(n) for n in range(100)]}
    reading = read(PORTALS["Amazon"])
    assert (len(reading.jobs), reading.complete, reading.problem) == (100, False, "Amazon: HTTP 500")


def test_one_strange_record_does_not_cost_the_others(web):
    web["boards/okta/jobs"] = {"jobs": [
        _greenhouse_job(id=2, absolute_url="https://www.okta.com/careers"),  # leads to the list, not to a job
        _greenhouse_job(id=3, title=None, absolute_url="https://www.okta.com/careers/3"),
        _greenhouse_job(id=None),
        _greenhouse_job(id=4, absolute_url="javascript:alert(4)"),
        {"nothing": "we know"}, "text", None,
        _greenhouse_job(),
    ]}
    reading = read(PORTALS["Okta"])
    assert ([job.source_id for job in reading.jobs], reading.skipped) == (["GH-okta-1"], 7)


@pytest.mark.parametrize("answer, message", [
    (404, "Okta: HTTP 404"),
    (503, "Okta: HTTP 503"),
    (httpx.ReadTimeout("slow"), "Okta: ReadTimeout"),
    (b"<html>Sorry</html>", "Okta: the answer isn't JSON"),
    ({"error": "moved"}, "Okta: the answer has another form than before"),
])
def test_no_answer_is_never_taken_for_no_openings(web, answer, message):
    web["boards/okta/jobs"] = answer
    with pytest.raises(SourceError) as problem:
        read(PORTALS["Okta"])
    assert str(problem.value) == message


def test_a_short_failure_is_tried_again(web):
    answers = iter([httpx.ConnectError("reset"), 502, {"jobs": [_greenhouse_job()]}])
    web["boards/okta/jobs"] = lambda options: next(answers)
    assert len(read(PORTALS["Okta"]).jobs) == 1


# ── Adzuna ───────────────────────────────────────────────────────────────────

@pytest.fixture
def adzuna(web, monkeypatch):
    for name, value in {"ADZUNA_APP_ID": "id", "ADZUNA_APP_KEY": "secret-key", "ADZUNA_TARGET_COMPANIES": "Zoho"}.items():
        monkeypatch.setattr(get_settings(), name, value)
    return web


def _adzuna_job(n: int, **changes) -> dict:
    return {
        "id": n, "title": "<strong>Python</strong> Developer", "company": {"display_name": "Zoho"}, "created": "2026-10-01T08:00:00Z",
        "location": {"display_name": "Koramangala, Bangalore"}, "redirect_url": f"https://www.adzuna.in/details/{n}",
        "description": "Short text …", **changes,
    }


def test_adzuna(adzuna):
    adzuna["search/1"] = {"results": [
        _adzuna_job(1, salary_min=600000, salary_max=900000.0, salary_is_predicted="0", contract_time="full_time"),
        _adzuna_job(2, salary_min=600000, salary_max=600000, salary_is_predicted="1", location={"display_name": "Tambaram"}),
        _adzuna_job(3, company={}, location={}), _adzuna_job(4, company={"display_name": "Unknown"}),
    ]}
    adzuna["/search/"] = {"results": []}
    first, second, third, fourth = read(PORTALS["Adzuna"]).jobs  # also found by company, but each only once
    assert (first.source_id, first.title, first.location) == ("ADZ-1", "Python Developer", "Koramangala, Bangalore")
    assert (first.salary_min, first.salary_max, first.salary_currency) == (600000, 900000, "INR")
    assert (second.salary_min, second.salary_currency) == (None, None)  # Adzuna's own estimate
    assert (second.location, third.location) == ("Tambaram, India", "India")  # the search was for India
    assert third.company == fourth.company == "Company not named"
    assert first.posted_date.isoformat() == "2026-10-01T02:30:00+00:00"  # 08:00 in India


def test_adzuna_finds_what_a_company_has_posted_itself(adzuna):
    """Its own filter for companies refused 15 of our 16 names, so the name is looked for in the text."""
    def answer(options: dict) -> dict:
        assert "company" not in options["params"]
        return {"results": [
            _adzuna_job(1), _adzuna_job(2, company={"display_name": "ZOHO CORP."}),
            _adzuna_job(3, company={"display_name": "Agency for Zohopartners"}), _adzuna_job(4, company={"display_name": "Weekday AI"}),
            _adzuna_job(5, company=None), _adzuna_job(6, company="Zoho"), _adzuna_job(7, company={}),
        ] if options["params"].get("what_phrase") == "Zoho" else []}

    adzuna["/search/"] = answer
    reading = read(PORTALS["Adzuna"])
    assert [job.source_id for job in reading.jobs] == ["ADZ-1", "ADZ-2"]
    assert (reading.problem, reading.skipped) == (None, 0)


def test_adzuna_keeps_what_it_has_when_a_search_fails(adzuna):
    adzuna["search/1"] = {"results": [_adzuna_job(1)]}
    adzuna["/search/"] = 500
    reading = read(PORTALS["Adzuna"])
    assert (len(reading.jobs), reading.complete, reading.problem) == (1, False, "3 of 5 searches failed")

    adzuna.clear()
    adzuna["/search/"] = 401
    with pytest.raises(SourceError) as problem:
        read(PORTALS["Adzuna"])
    assert "secret-key" not in str(problem.value)


# ── Apify (LinkedIn and Indeed), paid for each search ────────────────────────

@pytest.fixture
def apify(web, monkeypatch):
    for name, value in {"APIFY_TOKEN": "token", "APIFY_LINKEDIN_INPUT": '{"urls": ["x"]}', "APIFY_INDEED_INPUT": ""}.items():
        monkeypatch.setattr(get_settings(), name, value)
    run = {"id": "r1", "status": "RUNNING", "defaultDatasetId": "d1"}
    web["/acts/"] = {"data": run}
    web["/actor-runs/r1"] = {"data": {**run, "status": "SUCCEEDED"}}
    web["/datasets/d1/items"] = []
    return web


def test_a_paid_search_has_limits(apify):
    read(PORTALS["LinkedIn"])
    (method, url, options), *_ = apify.calls
    assert (method, options["json"]) == ("POST", {"urls": ["x"]})
    assert options["params"] == {"maxItems": 50, "maxTotalChargeUsd": 1.0, "timeout": 600}
    assert "token" not in url and options["headers"] == {"Authorization": "Bearer token"}


@pytest.mark.parametrize("item, expected", [
    (  # LinkedIn
        {
            "id": "4482", "title": "Senior Backend Engineer", "companyName": "ixigo", "location": "Bengaluru, India",
            "link": "https://in.linkedin.com/jobs/view/4482", "descriptionHtml": "<p>Python</p>", "employmentType": "Full-time",
            "postedAt": "2026-12-20", "salary": "",
        },
        ("LI-4482", "Senior Backend Engineer", "ixigo", "Bengaluru, India", "<p>Python</p>", "Full-time"),
    ),
    (  # Indeed, with other names and lists
        {
            "id": "f97c", "positionName": "Software Developer", "company": "Zoho", "location": "Mansarovar",
            "url": "https://in.indeed.com/viewjob?jk=f97c", "description": "Java", "jobType": ["Full-time", "Permanent"],
        },
        ("LI-f97c", "Software Developer", "Zoho", "Mansarovar, India", "Java", "Full-time, Permanent"),
    ),
    (  # Parts with a structure of their own, and no id
        {
            "title": "ML Engineer", "company": {"name": "NVIDIA"}, "location": {"displayName": "Pune, India"},
            "url": "https://example.com/jobs/42", "description": "PyTorch",
        },
        ("LI-", "ML Engineer", "NVIDIA", "Pune, India", "PyTorch", None),
    ),
])
def test_what_paid_searches_find(apify, item, expected):
    apify["/datasets/d1/items"] = [item, {"companyName": "No title", "url": "https://example.com/1"}]
    reading = read(PORTALS["LinkedIn"])
    job, = reading.jobs
    own_id, *facts = expected
    assert [getattr(job, name) for name in ("title", "company", "location", "description", "job_type")] == facts
    assert job.source_id.startswith(own_id) and len(job.source_id) > 3
    assert reading.skipped == 1 and not reading.complete


def test_a_job_without_an_id_keeps_the_one_we_give_it(apify):
    apify["/datasets/d1/items"] = [{"title": "Dev", "company": "X", "url": "https://in.indeed.com/viewjob?jk=zzz"}]
    first, again = (read(PORTALS["Indeed"]).jobs[0].source_id for _ in range(2))
    assert first == again and first.startswith("IND-") and len(first) == 16


@pytest.mark.parametrize("answer, refused", [(402, True), (400, True), (500, False), (httpx.ReadTimeout("slow"), False)])
def test_a_paid_search_is_never_repeated(apify, answer, refused):
    """After a timeout it may be running, and billed. Only a clear "no" means it isn't."""
    apify["/acts/"] = answer
    with pytest.raises(SourceError) as problem:
        read(PORTALS["LinkedIn"])
    assert isinstance(problem.value, Refused) is refused
    assert len(apify.calls) == 1


def test_a_paid_search_with_a_typing_mistake_in_its_settings_is_not_started(apify, monkeypatch):
    monkeypatch.setattr(get_settings(), "APIFY_LINKEDIN_INPUT", '{"urls": [')
    with pytest.raises(Refused, match="APIFY_LINKEDIN_INPUT isn't valid JSON"):
        read(PORTALS["LinkedIn"])
    assert apify.calls == []


def test_paid_results_are_fetched_even_when_the_search_ends_badly(apify, monkeypatch):
    apify["/datasets/d1/items"] = [{"id": "1", "title": "Dev", "company": "X", "url": "https://example.com/1"}]
    apify["/actor-runs/r1"] = {"data": {"id": "r1", "status": "TIMED-OUT", "defaultDatasetId": "d1"}}
    reading = read(PORTALS["LinkedIn"])
    assert (len(reading.jobs), reading.problem) == (1, "the search ended with TIMED-OUT")

    # One that never ends is stopped, so that it can't go on costing money.
    monkeypatch.setattr(scrapers, "_APIFY_PATIENCE_S", -1)
    apify["/actor-runs/r1"] = {"data": {"id": "r1", "status": "ABORTING", "defaultDatasetId": "d1"}}
    apify.calls.clear()
    assert len(read(PORTALS["LinkedIn"]).jobs) == 1
    assert ("POST", "https://api.apify.com/v2/actor-runs/r1/abort") in [(method, url) for method, url, _ in apify.calls]


def test_sources_without_a_key_are_left_out(monkeypatch):
    assert not any(PORTALS[name].is_set_up for name in ("Adzuna", "LinkedIn", "Indeed"))
    assert PORTALS["Okta"].is_set_up
    monkeypatch.setattr(get_settings(), "APIFY_TOKEN", "token")
    assert PORTALS["LinkedIn"].is_set_up
