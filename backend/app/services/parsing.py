"""Turns the text of a résumé into a profile: title, years, skills and fields of work.

RESUME_PARSER picks the reader:
  - "gemini": a language model that understands any layout.
  - "regex": simple rules, for tests and for when Gemini can't be reached.

What a résumé doesn't say stays empty and is never made up: the profile decides which
jobs a person gets to see.
"""
import json
import logging
import re
from datetime import datetime, timezone

from app.core.config import get_settings
from app.services.gemini import gemini_call
from app.services.job_text import clip
from app.services.roles import OTHER, classify_role
from app.services.skills import extract_skills, group_skills, normalize_skills

logger = logging.getLogger(__name__)

MAX_YEARS = 40


def parse_resume_text(text: str) -> dict:
    if get_settings().RESUME_PARSER == "gemini":
        try:
            return _read_with_gemini(text)
        except Exception:  # noqa: BLE001 (a simple profile is better than none)
            logger.exception("Gemini couldn't read a résumé, using the simple rules")
    return _read_with_rules(text)


# ── Gemini ───────────────────────────────────────────────────────────────────

_MAX_LETTERS = 15_000  # several pages

_STRINGS = {"type": "array", "items": {"type": "string"}}
_PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "current_title": {"type": ["string", "null"]},
        "total_years_experience": {"type": ["number", "null"]},
        "technical_skills": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"category": {"type": "string"}, "skills": _STRINGS},
                "required": ["category", "skills"],
            },
        },
        "domain_expertise": _STRINGS,
        "summary": {"type": ["string", "null"]},
    },
    "required": ["current_title", "total_years_experience", "technical_skills", "domain_expertise", "summary"],
}

_PROMPT = """You read résumés for a job search. Fill in the profile from the résumé below.

- current_title: the latest job title, or the one the person is looking for. null if there is none.
- total_years_experience: years of paid work, without internships and studies. If the résumé
  doesn't state it, add up the employment dates without counting parallel jobs twice. 0 for
  someone who hasn't worked yet, null if you can't tell.
- technical_skills: only technologies and tools that the résumé names, in short groups such as
  Languages, Frameworks, Data or Cloud, with their usual names ("PostgreSQL", not "postgres").
- domain_expertise: 2 to 5 fields the person has worked in, such as "Payments" or "Distributed Systems".
- summary: 2 or 3 sentences on what the person did in the last years: what they built, with what,
  and at which level. No names of people or companies.

Never guess: leave out whatever the résumé doesn't show.

RÉSUMÉ:
"""


def _read_with_gemini(text: str) -> dict:
    answer = gemini_call(f"models/{get_settings().GEMINI_PARSE_MODEL}:generateContent", {
        "contents": [{"role": "user", "parts": [{"text": _PROMPT + text[:_MAX_LETTERS]}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": _PROFILE_SCHEMA},
    })
    parts = answer["candidates"][0]["content"]["parts"]
    found = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))

    # The schema forces the shape, not sensible values.
    groups, seen = [], set()
    for group in found.get("technical_skills") or []:
        names = [name for name in normalize_skills(group.get("skills")) if name.lower() not in seen]
        seen.update(name.lower() for name in names)
        if names:
            groups.append({"category": clip(str(group.get("category") or "Other"), 40), "skills": names[:30]})
    return {
        "current_title": clip(str(found.get("current_title") or "").strip(), 120) or None,
        "total_years_experience": _sensible_years(found.get("total_years_experience")),
        "technical_skills": groups[:12],
        "domain_expertise": [clip(str(field).strip(), 60) for field in found.get("domain_expertise") or [] if field][:6],
        "summary": clip(str(found.get("summary") or "").strip(), 800) or None,
        "parser": "gemini",
    }


def _sensible_years(years) -> float | None:
    if isinstance(years, bool) or not isinstance(years, (int, float)):
        return None
    return round(min(max(float(years), 0), MAX_YEARS), 1)


# ── Simple rules ─────────────────────────────────────────────────────────────

def _read_with_rules(text: str) -> dict:
    return {
        "current_title": _title(text),
        "total_years_experience": _sensible_years(_years(text)),
        "technical_skills": group_skills(extract_skills(text)),
        "domain_expertise": [],
        "summary": None,
        "parser": "regex",
    }


_STUDIES = re.compile(
    r"\b(?:education|academics?|b\.?\s?tech|b\.?\s?e|m\.?\s?tech|b\.?\s?sc|m\.?\s?sc|bca|mca|mba|ph\.?\s?d|bachelor\w*|master of|masters?"
    r"|degree|diploma|university|college|school|institute|c?gpa|percentage|hsc|ssc|cbse|certificat\w+|course\w*)\b",
    re.I,
)
_INTERNSHIP = re.compile(r"\b(?:intern|interns|internship|trainee)\b", re.I)


def _title(text: str) -> str | None:
    """The first short line at the top that is an engineering job title."""
    for line in [line.strip() for line in text.splitlines() if line.strip()][:12]:
        title = re.split(r"\s*(?:[|•·,]| - | [–—] | at | with )\s*", line)[0].strip(" .:-")
        if len(title) <= 60 and not re.search(r"\d|@", title) and not _STUDIES.search(title) and classify_role(title) != OTHER:
            return title
    return None


_STATED = re.compile(
    r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)(?:\s*(?:and\s*)?(\d{1,2})\s*(?:months?|mos?))?\b[^.\n\d]{0,60}?\bexp"
    r"|\bexp(?:erience)?\b\s*(?:of|:|-|–)*\s*(?:over\s*)?(\d{1,2}(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
    re.I,
)
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = rf"(?:({'|'.join(_MONTHS)})[a-z]*\.?,?\s*'?|(0?[1-9]|1[0-2])\s*[/.]\s*)?((?:19|20)\d{{2}}|(?<=')\d{{2}})"
_PERIOD = re.compile(rf"\b{_DATE}\s*(?:-|–|—|to|till|until)+\s*(?:{_DATE}|(present|current|now|today|date|ongoing))\b", re.I)
# Dates below these headings aren't jobs, until a heading about work follows.
_WORK_HEADING = re.compile(r"\b(?:experience|employment|work history|career)\b", re.I)
_OTHER_HEADING = re.compile(
    r"\b(?:education|academics?|qualifications?|certificat\w+|courses?|projects?|awards?|achievements?|publications?|volunteer\w*)\b", re.I
)


def _years(text: str) -> float | None:
    """Years of work: as stated, otherwise added up from the dates of the jobs."""
    stated = [
        float(years or other) + int(months or 0) / 12 for years, months, other in _STATED.findall(text)
        if float(years or other) <= MAX_YEARS
    ]
    if stated:
        return max(stated)

    now = datetime.now(timezone.utc)
    months: set[int] = set()  # every month in which the person had a job, so parallel jobs count once
    about_work, previous, internships = True, "", False
    for line in filter(None, map(str.strip, text.splitlines())):
        if len(line) <= 45 and not re.search(r"\d", line) and (_WORK_HEADING.search(line) or _OTHER_HEADING.search(line)):
            about_work = bool(_WORK_HEADING.search(line))
        for period in _PERIOD.finditer(line) if about_work else ():
            nearby = f"{previous}\n{line}"
            if _INTERNSHIP.search(nearby):
                internships = True
            elif not _STUDIES.search(line):
                months.update(_months_of(period, now))
        previous = line
    if months:
        return len(months) / 12
    return 0 if internships or re.search(r"\b(?:fresher|fresh graduate|recent graduate|final[- ]year)\b", text, re.I) else None


def _months_of(period: re.Match, now: datetime) -> range:
    """The months of "Jan 2020 – Mar 2023" or "2021 – Present", counted from year 0."""
    word, number, year, end_word, end_number, end_year, still = period.groups()

    def month(word: str | None, number: str | None) -> int | None:
        return _MONTHS.index(word.lower()) if word else int(number) - 1 if number else None

    def full(year: str) -> int:
        return int(year) if len(year) == 4 else 2000 + int(year)

    first = month(word, number)
    if still:
        # "2021 – Present" may have begun in any month: take the middle of the year.
        begin, end = full(year) * 12 + (6 if first is None else first), now.year * 12 + now.month
    else:
        last = month(end_word, end_number)
        begin, end = full(year) * 12 + (first or 0), full(end_year) * 12 + (0 if last is None else last + 1)
    return range(begin, min(end, now.year * 12 + now.month))
