"""GET /api/jobs/eligible: which jobs fit a person, and in which order."""
from datetime import datetime, timezone

import pytest

from app.services.embedding import embed_text


@pytest.fixture
def matches(client, person):
    me, resume_id = person

    def ask(**params) -> dict:
        reply = client.get("/api/jobs/eligible", params={"resume_id": resume_id, **params}, headers=me)
        assert reply.status_code == 200, reply.text
        return reply.json()
    return ask


def _titles(answer: dict) -> list[str]:
    return [job["title"] for job in answer["eligible_jobs"]]


@pytest.mark.parametrize("mode", ["semantic", "direct"])
def test_the_best_match_is_found_among_many_newer_jobs(matches, add_jobs, mode):
    vector = embed_text("some job")
    add_jobs(1, title="Perfect", technical_skills=["Python", "Django"], posted_date=datetime(2026, 1, 1, tzinfo=timezone.utc), embedding=vector)
    add_jobs(80, technical_skills=["COBOL"], embedding=vector)
    answer = matches(match_mode=mode, limit=10)
    assert _titles(answer)[0] == "Perfect"
    assert (answer["total_eligible"], len(answer["eligible_jobs"])) == (81, 10)


def test_pages_show_every_job_once(matches, add_jobs):
    add_jobs(25)
    pages = [_titles(matches(limit=10, offset=offset)) for offset in (0, 10, 20, 30)]
    assert [len(page) for page in pages] == [10, 10, 5, 0]
    assert len({title for page in pages for title in page}) == 25


def test_similar_text_counts(matches, add_jobs):
    add_jobs(1, title="Far", embedding=embed_text("pastry chef"))
    add_jobs(1, title="Near", embedding=embed_text("python"))  # the same text as the résumé
    add_jobs(1, title="No vector yet")
    answer = matches()
    assert _titles(answer)[0] == "Near"
    assert answer["eligible_jobs"][0]["semantic_similarity"] == pytest.approx(100, abs=0.01)
    assert answer["total_eligible"] == 3


@pytest.mark.parametrize("filters", [
    {"location": ["Delhi, India"]},
    {"location": ["Delhi, India", "Pune, Maharashtra, IND"]},
    {"companies": ["Acme, Inc."]},
    {"roles": ["Data", "Frontend"], "q": "engineer"},
    {"experience_min": 2, "experience_max": 4},
])
def test_the_preview_and_the_result_count_the_same_jobs(client, matches, add_jobs, filters):
    add_jobs(3, location="Delhi, India", role_category="Data")
    add_jobs(4, location="Pune, Maharashtra, IND", company="Acme, Inc.", required_experience_years=3)
    add_jobs(5, location="Mumbai, India", role_category="Frontend")
    expected = {"Delhi, India": 3, "Pune, Maharashtra, IND": 4, "Acme, Inc.": 4, "Data": 3, "Frontend": 5}
    values = [value for name in ("location", "companies", "roles") for value in filters.get(name, [])]
    preview = client.get("/api/jobs/search", params=filters).json()["total"]
    assert preview == (sum(expected[value] for value in values) or 4)
    assert matches(**filters)["total_eligible"] == preview


def test_the_previous_website_still_works(matches, client, add_jobs):
    """It is still open in some browsers for a while after an update."""
    add_jobs(2, title="Python Engineer", location="Delhi, India", required_experience_years=2)
    add_jobs(3, title="Go Engineer", role_category="Data", required_experience_years=5, location="Pune, India")
    assert matches(title_keyword="python", max_experience=3)["total_eligible"] == 2
    assert matches(roles="Backend,Data", sources="Acme,Other")["total_eligible"] == 5
    assert client.get("/api/jobs/search?location=Delhi, India,Pune, India").json()["total"] == 5


@pytest.mark.parametrize("query", [
    "posted_within_days=999999999", "posted_within_days=0", "limit=99999999999999999999", "offset=99999999999999999999",
    "experience_min=99999999999999999999", "experience_max=-1", "sort_by=banana", "q=%00", "locaton=Pune",
    "q=" + "x" * 201, "salary_min=99999999999999999999",
])
def test_impossible_values_are_refused(client, query):
    assert client.get(f"/api/jobs/search?{query}").status_code == 422


def test_only_your_own_finished_resume(client, person, guest, db):
    me, resume_id = person
    assert client.get(f"/api/jobs/eligible?resume_id={resume_id}").status_code == 401
    assert client.get(f"/api/jobs/eligible?resume_id={resume_id}", headers=guest("m@example.com")).status_code == 404
