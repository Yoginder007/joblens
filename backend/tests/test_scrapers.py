"""Unit tests for career-page URL parsing → job ID extraction (no network)."""
import pytest

from app.domains.ingestion.scrapers import (
    available_portals,
    extract_board_token,
    extract_job_id_from_url,
    extract_skills,
    is_valid_job_url,
    run_scraper_for_company,
    strip_html,
)


@pytest.mark.parametrize("url, expected", [
    ("https://boards.greenhouse.io/razorpay", "razorpay"),
    ("https://boards.greenhouse.io/razorpay/jobs/5512345", "razorpay"),
    ("https://jobs.lever.co/cred/", "cred"),
    ("https://jobs.lever.co/atlassian/2b8c-uuid", "atlassian"),
    ("https://www.uber.com/global/en/careers/list/", None),
    ("", None),
])
def test_extract_board_token(url, expected):
    assert extract_board_token(url) == expected


@pytest.mark.parametrize("url, expected", [
    ("https://www.amazon.jobs/en/jobs/10428414/sde-1", "10428414"),
    ("https://www.amazon.jobs/en/jobs/10423408/software-development-engineer", "10423408"),
    ("https://boards.greenhouse.io/razorpay/jobs/5512345", "5512345"),
    ("https://www.uber.com/global/en/careers/list/136541/", "136541"),
    ("https://jobs.lever.co/cred/2b8c9d1e-4f5a-6b7c-8d9e-0f1a2b3c4d5e",
     "2b8c9d1e-4f5a-6b7c-8d9e-0f1a2b3c4d5e"),
    ("https://razorpay.com/jobs/", None),       # career-root, no specific id
    ("https://www.uber.com/careers/", None),
    ("", None),
])
def test_extract_job_id_from_url(url, expected):
    assert extract_job_id_from_url(url) == expected


def test_is_valid_job_url_rejects_career_roots(monkeypatch):
    # Career-root pages have no posting id → invalid regardless of environment.
    assert is_valid_job_url("https://razorpay.com/jobs/") is False
    assert is_valid_job_url("") is False


def test_is_valid_job_url_accepts_specific_posting():
    # Local/deterministic env bypasses the live HEAD check.
    assert is_valid_job_url("https://www.amazon.jobs/en/jobs/10428414/sde-1") is True


def test_strip_html():
    assert strip_html("<p>Hello<br>World</p>") == "Hello\nWorld"
    assert strip_html("Plain &amp; clean") == "Plain & clean"


@pytest.mark.parametrize("text, expected_subset", [
    ("We use Python, Go and Kubernetes daily.", {"Python", "Go", "Kubernetes"}),
    ("Strong Java and Spring Boot background; AWS a plus.", {"Java", "Spring", "AWS"}),
    ("Golang microservices on GCP.", {"Go", "Microservices", "GCP"}),
    ("No tech here.", set()),
])
def test_extract_skills(text, expected_subset):
    found = set(extract_skills(text))
    assert expected_subset.issubset(found)


def test_extract_skills_avoids_substring_false_positives():
    # "R" must not match inside ordinary words; "Go" must not match "Google".
    found = set(extract_skills("Google good morning narrative"))
    assert "Go" not in found
    assert "R" not in found


def test_available_portals_shape():
    portals = available_portals()
    names = {p["company"] for p in portals}
    # Core portals are represented, including the Indian live boards.
    assert {"CRED", "Amazon", "Okta", "Adzuna"} <= names
    assert {"Paytm", "Meesho", "Razorpay", "Groww"} <= names
    razorpay = next(p for p in portals if p["company"] == "Razorpay")
    assert razorpay["live"] is True
    assert razorpay["careers_url"].startswith("http")
    # Every portal carries a UI group bucket.
    assert {p["group"] for p in portals} <= {"india", "global", "aggregator"}
    assert next(p for p in portals if p["company"] == "Paytm")["group"] == "india"


def test_extract_experience_years_prefers_context_max():
    from app.domains.ingestion.scrapers import extract_experience_years

    # Context mentions win, and the MAX of them is the requirement.
    assert extract_experience_years(
        "8+ years of experience building services; 2 years with React experience"
    ) == 8
    assert extract_experience_years("3+ years of backend experience") == 3
    # No context mention → conservative min of generic figures.
    assert extract_experience_years("ships in 2 years, roadmap spans 5 years") == 2
    assert extract_experience_years("") == 0
    assert extract_experience_years("no numbers here") == 0


def test_every_portal_has_a_live_fetcher():
    """No portal may serve hand-written postings: each one maps to a real source."""
    from app.domains.ingestion.scrapers import _FETCHERS, CAREER_PAGES

    assert "curated" not in _FETCHERS
    assert {cfg["ats"] for cfg in CAREER_PAGES.values()} <= set(_FETCHERS)


def test_normalize_drops_non_tech_when_tech_only():
    from app.domains.ingestion.scrapers import _normalize

    sales = {"title": "Mid-Market Account Executive", "location": "Bengaluru, India",
             "job_url": "https://example.com/jobs/1", "source_id": "X-1"}
    eng = {"title": "Senior Backend Engineer", "location": "Bengaluru, India",
           "job_url": "https://example.com/jobs/2", "source_id": "X-2"}
    # INGEST_TECH_ONLY defaults to True.
    assert _normalize("Acme", dict(sales), require_real_url=False) is None
    normalized = _normalize("Acme", dict(eng), require_real_url=False)
    assert normalized is not None
    assert normalized["role_category"] == "Backend"


@pytest.mark.parametrize("raw, expected", [
    ("2026-09-16T09:11:57-04:00", "2026-09-16T13:11:57+00:00"),  # Greenhouse
    (1757916149833, "2025-09-15T06:02:29.833000+00:00"),          # Lever (ms)
    ("December 24, 2025", "2025-12-24T00:00:00+00:00"),           # Amazon
    ("2026-10-01T08:00:00Z", "2026-10-01T08:00:00+00:00"),        # Adzuna
    ("30+ days ago", None),
    ("2999-01-01", None),
    ("", None),
    (None, None),
])
def test_parse_posted_date(raw, expected):
    from app.domains.ingestion.scrapers import parse_posted_date

    parsed = parse_posted_date(raw)
    assert (parsed.isoformat() if parsed else None) == expected


class _Resp:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code

    def json(self):
        return self._payload


def test_strip_html_keeps_lists_readable_and_decodes_double_escapes():
    raw = "&lt;p&gt;About&amp;nbsp;you&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;Go&lt;/li&gt;&lt;/ul&gt;"
    assert strip_html(raw) == "About you\n\n• Python\n• Go"


def test_greenhouse_keeps_the_whole_description(monkeypatch):
    from app.domains.ingestion import scrapers

    body = "<p>" + "Intro text. " * 300 + "</p><p>Requirements: Kubernetes</p>"
    monkeypatch.setattr(scrapers.httpx, "get", lambda *a, **k: _Resp({"jobs": [{
        "id": 1, "title": "SRE", "content": body, "first_published": "2026-09-16T09:11:57-04:00",
        "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
        "location": {"name": "Pune, India"},
    }]}))
    job = scrapers._greenhouse("Acme", "https://boards.greenhouse.io/acme")[0]
    assert job["description"].endswith("Requirements: Kubernetes")
    assert job["posted_date"].date().isoformat() == "2026-09-16"


def test_lever_reads_requirements_from_lists(monkeypatch):
    from app.domains.ingestion import scrapers

    monkeypatch.setattr(scrapers.httpx, "get", lambda *a, **k: _Resp([{
        "id": "abc", "text": "Backend Engineer", "createdAt": 1757916149833,
        "descriptionPlain": "Join our payments team.",
        "lists": [{"text": "What you will need",
                   "content": "<li>4+ years of experience with Java</li><li>Kafka</li>"}],
        "additionalPlain": "Our data team loves Python.",
        "hostedUrl": "https://jobs.lever.co/acme/abc", "categories": {"location": "Bengaluru"},
    }]))
    job = scrapers._lever("Acme", "https://jobs.lever.co/acme")[0]
    assert {"Java", "Kafka"} <= set(job["technical_skills"])
    assert "Python" not in job["technical_skills"]  # boilerplate isn't a requirement
    assert job["required_experience_years"] == 4
    assert "What you will need" in job["description"]
    assert job["description"].endswith("Our data team loves Python.")


def test_clip_description_cuts_on_a_word_boundary():
    from app.domains.ingestion.scrapers import _MAX_DESCRIPTION, clip_description

    assert clip_description("", "none") == "none"
    assert clip_description("short", "none") == "short"
    clipped = clip_description("word " * 5000, "none")
    assert len(clipped) <= _MAX_DESCRIPTION and clipped.endswith("word…")


def test_missing_board_raises_instead_of_looking_empty(monkeypatch):
    from app.domains.ingestion import scrapers

    monkeypatch.setattr(scrapers.httpx, "get", lambda *a, **k: _Resp({}, 404))
    for company in ("Groww", "CRED", "Amazon"):
        with pytest.raises(scrapers.SourceError, match="HTTP 404"):
            run_scraper_for_company(company)


@pytest.mark.parametrize("status, kept", [(200, True), (403, True), (429, True), (404, False), (410, False)])
def test_link_check_only_drops_postings_that_are_gone(monkeypatch, status, kept):
    from app.domains.ingestion import scrapers

    monkeypatch.setattr(scrapers, "_live_checks_enabled", lambda: True)
    monkeypatch.setattr(scrapers.httpx, "head", lambda *a, **k: _Resp({}, status))
    monkeypatch.setattr(scrapers.httpx, "get", lambda *a, **k: _Resp({}, status))
    assert is_valid_job_url("https://example.com/job?gh_jid=8805655002") is kept


def test_link_check_keeps_job_when_site_times_out(monkeypatch):
    from app.domains.ingestion import scrapers

    def timeout(*a, **k):
        raise scrapers.httpx.ReadTimeout("slow")

    monkeypatch.setattr(scrapers, "_live_checks_enabled", lambda: True)
    monkeypatch.setattr(scrapers.httpx, "head", timeout)
    assert is_valid_job_url("https://example.com/job?gh_jid=8805655002") is True


def test_amazon_survives_one_failing_city(monkeypatch):
    from app.domains.ingestion import scrapers

    def get(url, params=None, **k):
        if params["city"] == "Pune":
            return _Resp({}, 500)
        return _Resp({"jobs": [{
            "id_icims": f"10{len(params['city'])}", "title": "Software Development Engineer",
            "description": "Build services.", "basic_qualifications": "3+ years of experience in Java",
            "preferred_qualifications": "Kafka", "posted_date": "December 24, 2025",
            "job_path": f"/en/jobs/10{len(params['city'])}/sde", "normalized_location": "Bengaluru, IND",
        }]})

    monkeypatch.setattr(scrapers.httpx, "get", get)
    jobs = run_scraper_for_company("Amazon")
    assert jobs and "3+ years of experience in Java" in jobs[0]["description"]
    assert jobs[0]["required_experience_years"] == 3
    assert jobs[0]["posted_date"].year == 2025
