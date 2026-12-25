"""The match score of a single job: plain numbers in, no database."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.domains.jobs.repository import JobToScore
from app.domains.matching.service import Person, calculate_match

NOW = datetime.now(timezone.utc)
SCALE = (0.5, 0.9)  # these similarities stand for 0 and 100 %


def _match(person_skills=("Python", "SQL"), job_skills=("Python", "SQL"), years=5, required=3, similarity=0.7, posted=NOW, mode="semantic"):
    job = JobToScore(uuid.uuid4(), list(job_skills), required, posted, similarity)
    person = Person.from_profile({"technical_skills": [{"skills": list(person_skills)}], "total_years_experience": years})
    return calculate_match(person, job, SCALE, mode)


def _score(**what) -> float:
    return _match(**what).match_score


def test_similarity_is_measured_between_the_two_ends_of_the_scale():
    assert [_match(similarity=s).semantic_similarity for s in (0.4, 0.5, 0.7, 0.9, 0.95)] == [0, 0, 50, 100, 100]
    assert _match(similarity=None).semantic_similarity is None


def test_more_shared_skills_score_higher():
    wanted = ["Python", "SQL", "Go", "Kafka"]
    scores = [_score(person_skills=wanted[:n], job_skills=wanted) for n in range(5)]
    assert scores == sorted(scores) and len(set(scores)) == 5


def test_five_of_five_says_more_than_one_of_one():
    many = ["Python", "SQL", "Go", "Kafka", "AWS"]
    assert _score(person_skills=many, job_skills=many) > _score(person_skills=many, job_skills=["Python"])


@pytest.mark.parametrize("mode", ["semantic", "direct"])
def test_a_job_that_says_nothing_neither_wins_nor_drops_out(mode):
    good, silent, bad = (
        _score(job_skills=skills, similarity=similarity, mode=mode)
        for skills, similarity in ((["Python", "SQL"], 0.8), ([], None), (["COBOL", "Ada", "Fortran"], 0.5))
    )
    assert good > silent > bad


def test_direct_looks_at_the_skills_only():
    assert _score(mode="direct", similarity=0.5) == _score(mode="direct", similarity=0.9)
    assert _score(similarity=0.5) < _score(similarity=0.9)


def test_what_lowers_a_score():
    best = _score()
    assert _score(years=2.5) == pytest.approx(best * 0.9, abs=0.1)  # half a year short
    assert _score(years=None) == _score(required=None) == pytest.approx(best * 0.95, abs=0.1)  # nobody knows
    assert _score(posted=NOW - timedelta(days=100)) == pytest.approx(best * 0.9, abs=0.1)


def test_scores_stay_between_0_and_100():
    assert 0 <= _score(person_skills=[], job_skills=["Go"] * 3, similarity=-1, years=2, posted=NOW - timedelta(days=999))
    skills = [f"Skill {n}" for n in range(40)]
    assert _score(person_skills=skills, job_skills=skills, similarity=1) <= 100


def test_other_spellings_are_the_same_skill():
    result = _match(person_skills=["JS", "k8s"], job_skills=["JavaScript", "javascript", "Kubernetes", "Go"])
    assert [(s.skill, s.found_in_resume) for s in result.matched_skills] == [
        ("JavaScript", True), ("Kubernetes", True), ("Go", False),
    ]
    assert result.skill_match_percentage == pytest.approx(66.7)


@pytest.mark.parametrize("what, words", [
    ({}, "You have all 2 skills it names."),
    ({"job_skills": ["Python"]}, "You have the skill it names."),
    ({"job_skills": ["Python", "Go", "Kafka"]}, "You have 1 of the 3 skills it names. Missing: Go, Kafka."),
    ({"job_skills": ["Go", "Kafka"]}, "Your résumé shows none of the 2 skills it names."),
    ({"job_skills": []}, "It names no skills that we know."),
    ({"years": 2.5}, "You have all 2 skills it names. It asks for 3 years, you have 2.5."),
    ({"required": None}, "You have all 2 skills it names. It doesn't say how much experience it asks for."),
    ({"posted": NOW - timedelta(days=100)}, "You have all 2 skills it names. It was posted over three months ago."),
])
def test_the_reason_in_words(what, words):
    assert _match(**what).reasoning == words


def test_long_lists_are_cut_in_the_reason():
    missing = ["Go", "Kafka", "AWS", "Rust", "Scala", "Perl"]
    assert _match(job_skills=["Python", *missing]).reasoning.endswith("Missing: Go, Kafka, AWS, Rust and 2 more.")


def test_reading_a_profile():
    groups = [{"category": "Languages", "skills": ["python", "JS"]}, {"category": "Other", "skills": ["Python"]}]
    assert Person.from_profile({"technical_skills": groups, "total_years_experience": 3.5}) == (["Python", "JavaScript"], 3.5)
    assert Person.from_profile(None) == ([], None)
