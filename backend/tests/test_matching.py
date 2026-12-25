"""Unit tests for the pure matching engine + embedding determinism (no DB)."""
from app.domains.matching.service import calculate_match, resume_skills
from app.services.embedding import embed_text


def _score(years: int, skills: set[str], job_skills: list[str], required: int, **more):
    return calculate_match(skills, years, job_skills, required, **more)


def test_hard_filter_rejects_underqualified():
    res = _score(2, {"python"}, ["Python"], 5)
    assert res.hard_filter_passed is False
    assert res.match_score == 0.0


def test_skill_overlap_scoring():
    profile = {"technical_skills": [{"category": "x", "skills": ["python", "aws"]}]}
    res = _score(5, resume_skills(profile), ["Python", "AWS", "Go"], 3)
    assert res.hard_filter_passed is True
    assert round(res.skill_match_percentage) == 67  # 2 of 3
    # Matched skills are reported with canonical display names.
    found = {s["skill"] for s in res.matched_skills if s["found_in_resume"]}
    assert found == {"Python", "AWS"}


def test_no_required_skills_is_perfect_overlap():
    assert _score(3, {"python"}, [], 0).skill_match_percentage == 100.0


def test_embedding_is_deterministic_and_normalised():
    import numpy as np

    a, b = embed_text("staff backend engineer"), embed_text("staff backend engineer")
    assert a == b  # stable across calls (SHA-256 seed, not random hash())
    assert abs(float(np.linalg.norm(a)) - 1.0) < 1e-5
