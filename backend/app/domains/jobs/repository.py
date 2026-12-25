"""All queries on jobs: filters, counts per filter value, and what the match score needs."""
import re
import uuid
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy import (
    ColumnElement,
    Select,
    String,
    Text,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    true,
    union_all,
)
from sqlalchemy.orm import Session, defer

from app.domains.jobs.filters import JobFilters, JobSearch
from app.domains.jobs.models import Job, JobPlace
from app.domains.jobs.schemas import FacetCounts
from app.services.embedding import cosine_similarity, is_usable
from app.services.places import places_meant_by
from app.services.skills import extract_skills, split_search

# Most jobs that are scored for one person at a time, newest first. Far above today's
# number; it only keeps a much longer list from filling the memory.
MAX_SCORED = 3000

# When it was posted. Sources that report no date fall back to the first time we saw the
# job: the closest honest answer, and what the job card shows. (``last_seen_at`` only says
# "still open". It moves with every refresh, so old jobs would look new.)
_POSTED = func.coalesce(Job.posted_date, Job.scraped_at)
_NEWEST_FIRST = (_POSTED.desc(), Job.id)
_POSTED_WITHIN = {"24h": 1, "3d": 3, "7d": 7, "14d": 14, "30d": 30, "90d": 90}  # days


class JobToScore(NamedTuple):
    """The few columns that a match score needs, without the long texts."""

    id: uuid.UUID
    skills: list[str]
    required_years: int | None
    posted: datetime
    similarity: float | None  # cosine, None when the job or the résumé has no vector


class JobRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, job_id: uuid.UUID) -> Job | None:
        return self.db.get(Job, job_id)

    def by_ids(self, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Job]:
        return {job.id: job for job in self.db.scalars(_short(select(Job).where(Job.id.in_(list(ids)))))}

    def search(self, f: JobSearch) -> list[Job]:
        # Every order ends with the id. Hundreds of jobs share a date, and without a last
        # word on ties, pages would repeat some jobs and leave out others.
        order = _NEWEST_FIRST
        if f.sort_by == "salary":
            order = (Job.salary_max.desc().nullslast(), *_NEWEST_FIRST)
        elif f.sort_by == "relevance" and (terms := _terms(f.q)):
            in_title = sum(case((_says(Job.title, *term), 1), else_=0) for term in terms)
            order = (in_title.desc(), *_NEWEST_FIRST)
        jobs = _short(select(Job).where(Job.is_active, *_conditions(f).values()))
        return list(self.db.scalars(jobs.order_by(*order).offset(f.offset).limit(f.limit)))

    def count(self, f: JobFilters) -> int:
        return self.db.scalar(select(func.count(Job.id)).where(Job.is_active, *_conditions(f).values())) or 0

    def count_values(self, f: JobFilters) -> tuple[int, FacetCounts]:
        """How many jobs pass the filters, and how many there are for each choice.

        A choice is counted as if nothing were chosen in its own filter: with "Backend"
        chosen, "Frontend" shows how many jobs it would add.
        """
        now = datetime.now(timezone.utc)
        posted = case(*[(_POSTED >= now - timedelta(days=days), label) for label, days in _POSTED_WITHIN.items()])
        counted = {
            "work_model": Job.work_model, "job_type": Job.job_type, "roles": Job.role_category, "sources": Job.source,
            "experience": func.coalesce(cast(Job.required_experience_years, String), "unknown"), "posted": posted,
        }
        conditions = _conditions(f)
        own = {name: conditions.pop(name, true()) for name in counted}
        # The costly conditions, like the words in the texts, are checked once for all counts.
        jobs = select(
            *[column.label(name) for name, column in counted.items()],
            *[case((condition, 1), else_=0).label(f"{name}_fits") for name, condition in own.items()],
        ).where(Job.is_active, *conditions.values()).cte("jobs_found")

        def fits(all_but: str | None = None) -> list[ColumnElement[bool]]:
            return [jobs.c[f"{name}_fits"] == 1 for name in counted if name != all_but]

        parts = [select(literal("total"), literal(""), func.count()).select_from(jobs).where(*fits())]
        parts += [
            select(literal(name), cast(jobs.c[name], String), func.count())
            .where(jobs.c[name].isnot(None), *fits(all_but=name)).group_by(jobs.c[name])
            for name in counted
        ]
        numbers: dict[str, dict[str, int]] = {name: {} for name in ("total", *counted)}
        for name, value, count in self.db.execute(union_all(*parts)):
            numbers[name][value] = count

        within, so_far = {}, 0
        for label in _POSTED_WITHIN:  # "7 days" includes "24 hours"
            so_far += numbers["posted"].get(label, 0)
            within[label] = so_far
        return numbers["total"][""], FacetCounts(
            work_model=numbers["work_model"], job_types=numbers["job_type"], roles=numbers["roles"],
            sources=numbers["sources"], experience=numbers["experience"], posted_within=within,
        )

    def count_by_source(self) -> dict[str, int]:
        return self._count_by(Job.source)

    def count_by_company(self) -> dict[str, int]:
        return self._count_by(Job.company)

    def _count_by(self, column) -> dict[str, int]:
        rows = self.db.execute(select(column, func.count()).where(Job.is_active).group_by(column))
        return dict(rows.tuples().all())

    def count_by_place(self) -> dict[str, int]:
        """Most jobs first."""
        rows = self.db.execute(
            select(JobPlace.place, func.count()).join(Job, Job.id == JobPlace.job_id).where(Job.is_active)
            .group_by(JobPlace.place).order_by(func.count().desc(), JobPlace.place)
        )
        return dict(rows.tuples().all())

    def count_skills(self) -> Counter[str]:
        lists = self.db.scalars(select(Job.technical_skills).where(Job.is_active))
        return Counter(skill for skills in lists for skill in skills or [])

    def to_score(
        self, f: JobFilters, max_years: float | None, embedding: list[float] | None, since: datetime | None = None
    ) -> list[JobToScore]:
        """Every job that passes the filters and doesn't ask for more than ``max_years``.

        ``since`` leaves out jobs that were already there at that time.
        """
        on_postgres = self.db.bind.dialect.name == "postgresql"
        columns = [Job.id, Job.technical_skills, Job.required_experience_years, _POSTED, Job.vector_key]
        if embedding is None:
            columns.append(literal(None))
        else:
            columns.append(Job.embedding.cosine_distance(embedding) if on_postgres else Job.embedding)
        jobs = select(*columns).where(Job.is_active, *_conditions(f).values())
        if max_years is not None:
            jobs = jobs.where(or_(Job.required_experience_years <= max_years, Job.required_experience_years.is_(None)))
        if since is not None:
            jobs = jobs.where(Job.scraped_at > since)

        def similarity(vector_key: str | None, last) -> float | None:
            if last is None or not is_usable(vector_key):
                return None
            return 1.0 - float(last) if on_postgres else cosine_similarity(embedding, last)

        return [
            JobToScore(job_id, skills or [], years, _in_utc(posted), similarity(vector_key, last))
            for job_id, skills, years, posted, vector_key, last
            in self.db.execute(jobs.order_by(*_NEWEST_FIRST).limit(MAX_SCORED))
        ]


def _short(jobs: Select[tuple[Job]]) -> Select[tuple[Job]]:
    """Leaves the long columns in the database: no list shows them."""
    return jobs.options(defer(Job.description, raiseload=True), defer(Job.embedding, raiseload=True))


def _in_utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)  # SQLite drops the time zone


# ── Filters ──────────────────────────────────────────────────────────────────

def _conditions(f: JobFilters) -> dict[str, ColumnElement[bool]]:
    """The filters that are set, each under its own name."""
    found: dict[str, ColumnElement[bool]] = {}
    if terms := _terms(f.q):
        found["q"] = and_(*[_mentions(*term) for term in terms])
    if f.location:
        found["location"] = or_(*[_is_in(place) for place in f.location])
    if f.work_model:
        found["work_model"] = Job.work_model == f.work_model.lower()
    if f.job_type:
        found["job_type"] = Job.job_type == f.job_type.lower()
    if f.roles:
        found["roles"] = Job.role_category.in_(f.roles)
    if f.sources:
        found["sources"] = func.lower(Job.source).in_([source.lower() for source in f.sources])
    if f.companies:
        found["companies"] = func.lower(Job.company).in_([company.lower() for company in f.companies])
    if f.experience_min or f.experience_max is not None:
        years = Job.required_experience_years
        in_range = years >= f.experience_min
        if f.experience_max is not None:
            in_range = and_(in_range, years <= f.experience_max)
        found["experience"] = or_(in_range, years.is_(None)) if f.experience_unknown else in_range
    if f.posted_within_days is not None:
        found["posted"] = _POSTED >= datetime.now(timezone.utc) - timedelta(days=f.posted_within_days)
    # A job without pay doesn't pass: nobody can tell whether it would.
    if f.salary_min is not None:
        found["salary_min"] = func.coalesce(Job.salary_max, Job.salary_min) >= f.salary_min
    if f.salary_max is not None:
        found["salary_max"] = func.coalesce(Job.salary_min, Job.salary_max) <= f.salary_max
    return found


def _is_in(place: str) -> ColumnElement[bool]:
    if known := places_meant_by(place):
        return Job.id.in_(select(JobPlace.job_id).where(JobPlace.place.in_(known)))
    return Job.location.icontains(place, autoescape=True)


# People write these with a space, a hyphen, or as one word.
_SPLIT_WORDS = re.compile(r"\b(front|back|full)[ -]?(end|stack)\b")
_MOST_TERMS = 12  # each one costs a look into every text


def _terms(q: str | None) -> list[tuple[str, str | None]]:
    """What has to appear in a job: words, and names of skills with their skill."""
    found = split_search(_SPLIT_WORDS.sub(r"\1_\2", (q or "").lower()))
    return list(dict.fromkeys(found))[:_MOST_TERMS]


def _mentions(typed: str, skill: str | None) -> ColumnElement[bool]:
    in_text = _says(Job.title + " " + Job.company + "\n" + Job.description, typed, skill)
    if skill is None:
        return in_text
    # "postgres" also finds the jobs that say "PostgreSQL".
    return or_(cast(Job.technical_skills, Text).contains(f'"{skill}"', autoescape=True), in_text)


def _says(column, typed: str, skill: str | None) -> ColumnElement[bool]:
    if skill and skill not in extract_skills(typed):
        # In small letters it is an everyday word, like "go" or "rest", so capitals decide.
        # And "Go-to-market" is another word.
        names = (skill, typed.capitalize(), typed.upper())
        return column.regexp_match("|".join(_whole_words(re.escape(name), "(?!-)") for name in names))
    typed = re.sub(r"(?<=[a-z]{3})(?<!s)s$", "", typed)  # "APIs" also finds "API" …
    plural = "(s|es)?" if re.search(r"[a-z]{3}$", typed) else ""  # … and "API" finds "APIs"
    words = re.escape(typed).replace(r"\ ", r"[\s/-]+").replace("_", "[ -]?")  # full_stack, see above
    return func.lower(column).regexp_match(_whole_words(words, plural))


def _whole_words(pattern: str, ending: str) -> str:
    """"java" isn't in "JavaScript"."""
    left = "(^|[^A-Za-z0-9+#])" if re.match(r"[A-Za-z0-9]", pattern) else ""
    right = "([^A-Za-z0-9+#]|$)" if re.search(r"[A-Za-z0-9+#]$", pattern) else ""
    return f"{left}{pattern}{ending}{right}"
