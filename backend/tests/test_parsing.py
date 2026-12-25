"""Reading a résumé's text: with Gemini, and with the simple rules when it can't be reached."""
import json
from datetime import datetime, timezone

import pytest

from app.core.config import get_settings
from app.services import parsing
from app.services.parsing import parse_resume_text

RESUME = """Jane Doe
Senior Backend Engineer | jane@example.com | +91 98765 43210
5 years of experience with Python, FastAPI and PostgreSQL on AWS.
Education
B.Tech CSE, NIT Trichy, 2015 - 2019"""


# ── Gemini ───────────────────────────────────────────────────────────────────

@pytest.fixture
def gemini(monkeypatch):
    """Switches Gemini on. ``answer`` is what it finds in the résumé."""
    monkeypatch.setattr(get_settings(), "RESUME_PARSER", "gemini")
    asked = []

    def switch_on(answer):
        def call(path, payload):
            asked.append((path, payload))
            if isinstance(answer, Exception):
                raise answer
            parts = [{"text": "Let me think…", "thought": True}, {"text": json.dumps(answer)}]
            return {"candidates": [{"content": {"parts": parts}}]}

        monkeypatch.setattr(parsing, "gemini_call", call)
        return asked
    return switch_on


def test_a_resume_read_by_gemini(gemini):
    asked = gemini({
        "current_title": " Senior Backend Engineer ", "total_years_experience": 5.25, "domain_expertise": ["Payments", ""],
        "summary": "Built payment services.",
        "technical_skills": [
            {"category": "Languages", "skills": ["python", " SQL ", ""]},
            {"category": "Frameworks", "skills": ["FastAPI", "Python", "k8s"]},
            {"category": "Empty", "skills": []},
        ],
    })
    assert parse_resume_text(RESUME) == {
        "current_title": "Senior Backend Engineer", "total_years_experience": 5.2, "domain_expertise": ["Payments"],
        "summary": "Built payment services.", "parser": "gemini",
        "technical_skills": [  # each skill once, with its usual name
            {"category": "Languages", "skills": ["Python", "SQL"]},
            {"category": "Frameworks", "skills": ["FastAPI", "Kubernetes"]},
        ],
    }
    (path, payload), = asked
    assert path == f"models/{get_settings().GEMINI_PARSE_MODEL}:generateContent"
    assert RESUME in payload["contents"][0]["parts"][0]["text"]
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert payload["generationConfig"]["responseJsonSchema"]["type"] == "object"


@pytest.mark.parametrize("years, kept", [(9999, 40), (-3, 0), (None, None), ("many", None), (True, None)])
def test_impossible_years(gemini, years, kept):
    gemini({"total_years_experience": years})
    assert parse_resume_text(RESUME)["total_years_experience"] == kept


def test_nothing_is_made_up_when_gemini_finds_nothing(gemini):
    gemini({"current_title": None, "total_years_experience": None, "technical_skills": [], "domain_expertise": None, "summary": ""})
    assert parse_resume_text("Hello") == {
        "current_title": None, "total_years_experience": None, "technical_skills": [], "domain_expertise": [], "summary": None,
        "parser": "gemini",
    }


def test_the_simple_rules_step_in_when_gemini_fails(gemini):
    gemini(RuntimeError("quota"))
    profile = parse_resume_text(RESUME)
    assert (profile["parser"], profile["total_years_experience"]) == ("regex", 5)


# ── Simple rules ─────────────────────────────────────────────────────────────

def test_a_resume_read_with_the_rules():
    assert parse_resume_text(RESUME) == {
        "current_title": "Senior Backend Engineer", "total_years_experience": 5, "domain_expertise": [], "summary": None,
        "parser": "regex",
        "technical_skills": [
            {"category": "Languages", "skills": ["Python"]},
            {"category": "Frameworks", "skills": ["FastAPI"]},
            {"category": "Data", "skills": ["PostgreSQL"]},
            {"category": "Cloud and infrastructure", "skills": ["AWS"]},
        ],
    }


def _years(text: str) -> float | None:
    return parse_resume_text(text)["total_years_experience"]


@pytest.mark.parametrize("text, years", [
    ("7+ years of professional experience", 7),
    ("Experience: 3.5 years", 3.5),
    ("4 years and 6 months of work experience", 4.5),
    ("2 years of experience in React. Over 6 years of total experience.", 6),
    ("Total experience - 10 yrs", 10),
    # Added up from the dates of the jobs
    ("Acme, Jan 2020 - Dec 2021\nOther, 01/2022 – 06/2022", 2.5),
    ("Acme: Jan 2020 to Dec 2021\nEvenings, Jul 2021 - Jun 2022", 2.5),  # half a year at both, counted once
    ("Acme, Mar'19 - Feb'21", 2),
    ("Acme, 2018 - 2020", 2),
    # Not work
    ("Experience\nAcme, Jan 2020 - Dec 2020\nEducation\nSomewhere, 2012 - 2016", 1),
    ("B.Tech, Delhi University, 2015 - 2019", None),
    ("Projects\nChat app, Jan 2020 - Dec 2021", None),
    ("Software Intern, Acme\nMay 2023 - Jul 2023", 0),
    ("Final-year student looking for a first job", 0),
    ("Our product grew for 50 years of experience", None),
    ("Python developer", None),
])
def test_years(text, years):
    assert _years(text) == years


def test_a_job_that_goes_on():
    now = datetime.now(timezone.utc)
    begin = now.year * 12 + now.month - 30  # 30 months, this one included
    assert _years(f"Acme, {begin % 12 + 1:02d}/{begin // 12} - Present") == pytest.approx(2.5)


@pytest.mark.parametrize("text, title", [
    ("Ravi\nData Engineer at Acme\nPune", "Data Engineer"),
    ("Ravi\nFull Stack Developer | React | Node", "Full Stack Developer"),
    ("Ravi\nBachelor of Software Engineering", None),
    ("Ravi\nWarehouse worker", None),
    ("", None),
])
def test_title(text, title):
    assert parse_resume_text(text)["current_title"] == title
