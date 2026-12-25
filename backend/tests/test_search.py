"""The public job search: filters, counts, order, options, and a single job."""
from datetime import datetime, timedelta, timezone

import pytest

from app.domains.jobs.repository import _terms
from app.domains.jobs.service import forget_options
from app.services.skills import extract_skills

NOW = datetime.now(timezone.utc)


@pytest.fixture
def search(client):
    def ask(**params) -> dict:
        reply = client.get("/api/jobs/search", params=params)
        assert reply.status_code == 200, reply.text
        return reply.json()
    return ask


def _titles(answer: dict) -> list[str]:
    return [job["title"] for job in answer["jobs"]]


# ── Words ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("typed, found", [
    ("java", {"Java"}),  # not JavaScript
    ("JavaScript", {"Script"}),
    ("go", {"Go"}),  # not Google or "going"
    ("c++", {"C++"}),
    ("c", {"C"}),
    (".net", {"NET"}),
    ("node", {"Node"}),
    ("full stack", {"Full", "Fullstack"}),
    ("fullstack", {"Full", "Fullstack"}),
    ("postgres", {"Postgres"}),  # its text says "PostgreSQL"
    ("api", {"API", "APIs"}),
    ("APIs", {"API", "APIs"}),
    ("kafka api", {"APIs"}),  # both words
    ("engineer acme", {"Java"}),  # the company counts, too
    ("100%", {"Percent"}),
    ("- & (.*)[", {"all"}),  # nothing to look for
    ("a.*b", set()),
    ("under_score", set()),
    # Commas, slashes and quotes only separate.
    ("Kafka, APIs", {"APIs"}),
    ("kafka/api", {"APIs"}),
    ('"kafka" (api).', {"APIs"}),
])
def test_words_are_found_as_whole_words(search, add_jobs, typed, found):
    texts = {
        "Java": "Java engineer", "Script": "JavaScript", "Go": "Go services", "Google": "Google is going on", "C++": "Modern C++.",
        "C": "Embedded C, please", "NET": "ASP.NET Core", "Node": "Node.js", "Full": "a full-stack role", "Fullstack": "Fullstack",
        "Postgres": "PostgreSQL", "API": "One API", "APIs": "Many APIs and Kafka", "Percent": "100% remote",
    }
    for title, text in texts.items():
        add_jobs(
            1, title=title, description=text, technical_skills=["PostgreSQL"] if title == "Postgres" else [],
            company="Acme" if title == "Java" else "Other",
        )
    found = set(texts) if found == {"all"} else found
    assert set(_titles(search(q=typed, limit=50))) == found


@pytest.mark.parametrize("typed, found", [
    # All names of a skill find the same jobs.
    ("kubernetes", {"K8s"}),
    ("k8s engineer", {"K8s"}),
    ("node.js", {"NodeJS"}),
    ("C# / .NET", {"C#", ".NET"}),
    ("dotnet", {"C#", ".NET"}),
    ("machine learning", {"ML"}),
    ("Spring Boot/Kafka", {"Spring"}),
    ("amazon web services", {"AWS"}),
    # A name of several words has to stand together.
    ("distributed systems", {"Distributed"}),
    # Everyday words only count when they are written like a name.
    ("go", {"Go"}),
    ("golang", {"Go"}),
    ("rest", {"REST"}),
    # A company, not the skill "Git"
    ("gitlab", {"GitLab"}),
    ("git", {"Git"}),
])
def test_skills_are_found_by_all_their_names(search, add_jobs, typed, found):
    texts = {
        "K8s": "K8s engineer", "NodeJS": "NodeJS", "C#": "Clean C# code", ".NET": "ASP.NET", "ML": "ML engineer",
        "Spring": "Springboot and Kafka", "AWS": "AWS", "Distributed": "Build distributed systems.",
        "Apart": "A distributed team that knows our systems", "Go": "Services in Go", "Verb": "Be the go-to person, and rest well",
        "REST": "REST APIs", "Git": "Git", "GitLab": "Join us",
    }
    for title, text in texts.items():
        add_jobs(1, title=title, description=text, technical_skills=extract_skills(text), company="GitLab" if title == "GitLab" else "Acme")
    assert set(_titles(search(q=typed, limit=50))) == found


def test_a_search_compares_each_word_once_and_not_endlessly_many():
    assert _terms("java JAVA,  java k8s") == [("java", "Java"), ("k8s", "Kubernetes")]
    assert len(_terms(" ".join("abcdefghijklmnopqrstuvwxyz"))) == 12


def test_titles_first_when_sorted_by_relevance(search, add_jobs):
    add_jobs(1, title="Platform Role", description="We need a backend engineer.")
    add_jobs(1, title="Backend Role", posted_date=NOW - timedelta(days=9), description="An engineer.")
    add_jobs(1, title="Backend Engineer", posted_date=NOW - timedelta(days=20))
    assert _titles(search(q="backend engineer", sort_by="relevance")) == ["Backend Engineer", "Backend Role", "Platform Role"]


# ── Places ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("typed, found", [
    (["bangalore"], {"Bangalore, Karnataka", "Bengaluru; Pune"}),
    (["Pune", "Remote"], {"Bengaluru; Pune", "Remote, India"}),
    (["India"], {"Bangalore, Karnataka", "Bengaluru; Pune", "Remote, India", "Koramangala, India", "Goa 100%"}),
    (["koramangala"], {"Koramangala, India"}),  # no place we know, so its text decides
    (["100%"], {"Goa 100%"}),
    (["Berlin"], set()),
])
def test_places_in_any_spelling(search, add_jobs, typed, found):
    for place in ("Bangalore, Karnataka", "Bengaluru; Pune", "Koramangala, India", "Goa 100%"):
        add_jobs(1, location=place, work_model=None)
    add_jobs(1, location="Remote, India", work_model="remote")
    assert {job["location"] for job in search(location=typed)["jobs"]} == found


# ── Other filters ────────────────────────────────────────────────────────────

def test_experience(search, add_jobs):
    for years in (0, 3, 5, None):
        add_jobs(1, title=str(years), required_experience_years=years)
    assert set(_titles(search())) == {"0", "3", "5", "None"}
    assert _titles(search(experience_max=0)) == ["0"]  # "Fresher" is a real limit
    assert set(_titles(search(experience_min=1, experience_max=4))) == {"3"}
    assert set(_titles(search(experience_min=4, experience_unknown=True))) == {"5", "None"}


def test_pay_only_finds_jobs_that_state_it(search, add_jobs):
    add_jobs(1, title="Silent")
    add_jobs(1, title="Low", salary_min=500_000, salary_max=800_000, salary_currency="INR")
    add_jobs(1, title="From", salary_min=1_200_000, salary_currency="INR")
    assert _titles(search(salary_min=1_000_000)) == ["From"]
    assert _titles(search(salary_max=1_000_000)) == ["Low"]
    assert _titles(search(sort_by="salary"))[0] == "Low"


def test_posted_means_the_posting_date_not_our_last_refresh(search, add_jobs):
    """A refresh touches every open job. That must not make old jobs look new."""
    add_jobs(1, title="new", posted_date=NOW - timedelta(days=2))
    add_jobs(1, title="old but open", posted_date=NOW - timedelta(days=90))
    # No date from the source: the first time we saw it.
    add_jobs(1, title="undated, new", scraped_at=NOW - timedelta(days=1.5))
    add_jobs(1, title="undated, old", scraped_at=NOW - timedelta(days=60))
    answer = search(posted_within_days=7)
    assert _titles(answer) == ["undated, new", "new"]  # newest first
    assert answer["facets"]["posted_within"] == {"24h": 0, "3d": 2, "7d": 2, "14d": 2, "30d": 2, "90d": 3}


def test_closed_jobs_are_not_found(search, add_jobs, client):
    job, = add_jobs(1, is_active=False)
    assert search()["total"] == 0
    detail = client.get(f"/api/jobs/{job.id}").json()  # but an old link still works
    assert (detail["title"], detail["is_active"], detail["description"]) == (job.title, False, "Build things.")
    assert client.get("/api/jobs/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/api/jobs/not-an-id").status_code == 404


@pytest.mark.parametrize("sort_by, q", [("date", None), ("salary", None), ("relevance", "engineer")])
def test_pages_show_every_job_once_even_when_dates_are_equal(search, add_jobs, sort_by, q):
    jobs = add_jobs(25, scraped_at=NOW)
    wish = {"sort_by": sort_by, "limit": 10} | ({"q": q} if q else {})
    seen = [job["id"] for offset in (0, 10, 20) for job in search(**wish, offset=offset)["jobs"]]
    assert seen == sorted(str(job.id) for job in jobs)


# ── Counts ───────────────────────────────────────────────────────────────────

def test_each_choice_is_counted_as_if_its_own_filter_were_empty(search, add_jobs):
    add_jobs(3, role_category="Backend", work_model="remote", required_experience_years=2)
    add_jobs(2, role_category="Backend", work_model="hybrid", required_experience_years=None)
    add_jobs(4, role_category="Data", work_model="remote", required_experience_years=7, source="Other")
    add_jobs(1, role_category="Data", work_model=None, title="Something else", description="x")
    answer = search(roles="Backend", work_model="remote", q="engineer")
    assert answer["total"] == 3 == len(answer["jobs"])
    counts = answer["facets"]
    assert counts["roles"] == {"Backend": 3, "Data": 4}  # among the remote ones
    assert counts["work_model"] == {"remote": 3, "hybrid": 2}  # among the backend ones
    assert counts["sources"] == {"Acme": 3}  # among those that pass both
    assert counts["experience"] == {"2": 3}
    everything = search()["facets"]
    assert everything["experience"] == {"2": 3, "7": 4, "unknown": 3}


def test_the_count_can_be_asked_for_alone(search, add_jobs):
    add_jobs(3)
    answer = search(include_facets=False, limit=1)
    assert (answer["total"], len(answer["jobs"]), answer["facets"]) == (3, 1, None)


# ── What there is to choose from ─────────────────────────────────────────────

def test_options_offer_only_what_open_jobs_have(client, add_jobs):
    add_jobs(2, location="Bangalore", role_category="ML / AI", technical_skills=["Python", "PyTorch"], company="beta")
    add_jobs(1, location="Bengaluru / Pune", role_category="Backend", technical_skills=["Python"], work_model=None, company="Alpha")
    add_jobs(1, location="Delhi", role_category="Data", is_active=False, company="Gone")
    options = client.get("/api/jobs/options").json()
    assert options["total"] == 3
    assert options["places"][0] == {"name": "Bengaluru", "also": ["bangalore", "banglore", "bengalore", "blr"], "jobs": 3}
    assert options["places"][1] == {"name": "India", "also": [], "jobs": 3}
    assert {place["name"] for place in options["places"]} == {"Bengaluru", "India", "Remote", "Pune"}
    assert options["companies"] == ["Alpha", "beta"]
    assert options["roles"] == ["Backend", "ML / AI"]  # in the order of the taxonomy
    assert options["keywords"] == ["Python", "PyTorch"]
    assert options["work_models"] == ["remote"]


def test_options_are_remembered_until_jobs_change(client, add_jobs):
    add_jobs(1)
    assert client.get("/api/jobs/options").json()["total"] == 1
    add_jobs(1)
    assert client.get("/api/jobs/options").json()["total"] == 1
    forget_options()
    assert client.get("/api/jobs/options").json()["total"] == 2


def test_portals_show_their_open_jobs(client, add_jobs):
    add_jobs(2, source="Okta")
    portals = {portal["company"]: portal for portal in client.get("/api/portals").json()}
    assert (portals["Okta"]["jobs"], portals["Okta"]["live"]) == (2, True)
    assert (portals["Groww"]["jobs"], portals["Groww"]["live"]) == (0, False)
    assert portals["Paytm"]["group"] == "india" and portals["LinkedIn"]["group"] == "aggregator"
