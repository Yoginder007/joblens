"""How well a job fits a person.

``calculate_match`` is plain Python without a database. ``MatchingService`` runs it on
every job that passes the filters.
"""
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal, NamedTuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domains.jobs.filters import JobFilters
from app.domains.jobs.models import Job
from app.domains.jobs.repository import JobRepository, JobToScore
from app.domains.jobs.schemas import JobDetail
from app.domains.matching import vectors
from app.domains.matching.schemas import EligibleJob, EligibleJobsResponse, MatchedSkillDetail
from app.domains.resumes.models import Resume
from app.services.embedding import is_usable
from app.services.skills import normalize_skills

MatchMode = Literal["semantic", "direct"]

# In place of a percentage we can't know: a job that says little must not beat one that
# is known to fit, nor drop below one that is known not to.
UNKNOWN = 30.0
# Many companies take somebody who is a year short, so those jobs stay in the list.
YEARS_SHORT = 1
_OLD = timedelta(days=90)


class Person(NamedTuple):
    skills: list[str]  # each once, in its one spelling
    years: float | None  # None: the résumé doesn't say

    @classmethod
    def from_profile(cls, profile: dict | None) -> "Person":
        profile = profile or {}
        groups = profile.get("technical_skills") or []
        return cls(
            normalize_skills(skill for group in groups for skill in group.get("skills") or []),
            profile.get("total_years_experience"),
        )


@dataclass
class MatchResult:
    match_score: float
    semantic_similarity: float | None  # how close the texts are in %, None when we can't tell
    skill_match_percentage: float
    matched_skills: list[MatchedSkillDetail]
    reasoning: str


def calculate_match(
    person: Person, job: JobToScore, scale: tuple[float, float], match_mode: MatchMode = "semantic"
) -> MatchResult:
    """Score one job from 0 to 100.

    ``scale``: which similarities stand for 0 and 100 % (see vectors.py).
    ``match_mode``: "semantic" looks at texts and skills, "direct" at the skills only.
    """
    has = {skill.lower() for skill in person.skills}
    wanted = normalize_skills(job.skills)
    matched = [skill for skill in wanted if skill.lower() in has]
    missing = [skill for skill in wanted if skill.lower() not in has]
    # As if every job listed one more skill that we don't know about: 5 of 5 says more
    # than 1 of 1.
    skills = (100 * len(matched) + UNKNOWN) / (len(wanted) + 1)

    text = None
    if job.similarity is not None:
        unrelated, ideal = scale
        text = min(max((job.similarity - unrelated) / (ideal - unrelated), 0), 1) * 100

    score = skills
    if match_mode == "semantic":
        settings = get_settings()
        score = settings.SEMANTIC_WEIGHT * (UNKNOWN if text is None else text) + settings.SKILL_WEIGHT * skills

    is_short = None not in (person.years, job.required_years) and person.years < job.required_years
    is_old = datetime.now(timezone.utc) - job.posted > _OLD
    if is_short:
        score *= 0.9
    elif person.years is None or job.required_years is None:
        score *= 0.95
    if is_old:
        score *= 0.9

    return MatchResult(
        match_score=round(score, 1),
        semantic_similarity=None if text is None else round(text, 1),
        skill_match_percentage=round(100 * len(matched) / len(wanted), 1) if wanted else 0.0,
        matched_skills=[
            MatchedSkillDetail(skill=skill, found_in_resume=skill in matched) for skill in matched + missing
        ],
        reasoning=_in_words(person, job, matched, missing, is_short, is_old),
    )


def _in_words(
    person: Person, job: JobToScore, matched: list[str], missing: list[str], is_short: bool, is_old: bool
) -> str:
    count = len(matched) + len(missing)
    if not count:
        sentences = ["It names no skills that we know."]
    elif not missing:
        sentences = [f"You have {'the skill' if count == 1 else f'all {count} skills'} it names."]
    elif not matched:
        sentences = [f"Your résumé shows none of the {count} skills it names." if count > 1 else f"It asks for {missing[0]}."]
    else:
        sentences = [f"You have {len(matched)} of the {count} skills it names. Missing: {_first(missing)}."]
    if job.required_years is None:
        sentences.append("It doesn't say how much experience it asks for.")
    elif is_short:
        sentences.append(f"It asks for {_years(job.required_years)}, you have {person.years:g}.")
    if is_old:
        sentences.append("It was posted over three months ago.")
    return " ".join(sentences)


def _first(skills: list[str], most: int = 4) -> str:
    return ", ".join(skills[:most]) + (f" and {len(skills) - most} more" if len(skills) > most else "")


def _years(years: float) -> str:
    return "1 year" if years == 1 else f"{years:g} years"


Ranking = list[tuple[uuid.UUID, MatchResult]]


class MatchingService:
    def __init__(self, db: Session):
        self.db = db
        self.jobs = JobRepository(db)

    def rank(
        self,
        resume: Resume,
        filters: JobFilters,
        *,
        match_mode: MatchMode = "semantic",
        min_score: float = 0.0,
        since: datetime | None = None,
        leave_out: Collection[uuid.UUID] = (),
    ) -> Ranking:
        """Every job that fits the person and the filters, best first.

        All of them get their score before anything is cut off. The newest jobs, or
        the nearest by text, are often not the best ones.
        """
        person = Person.from_profile(resume.parsed_data)
        scale = vectors.scale(self.db)
        jobs = self.jobs.to_score(
            filters, None if person.years is None else person.years + YEARS_SHORT,
            resume.embedding if is_usable(resume.vector_key) else None, since,
        )
        ranking = [
            (job.id, calculate_match(person, job, scale, match_mode)) for job in jobs if job.id not in leave_out
        ]
        # Equal scores stay in the order they came in: newest first.
        return sorted(
            (match for match in ranking if match[1].match_score >= min_score),
            key=lambda match: match[1].match_score, reverse=True,
        )

    def with_jobs(self, ranking: Ranking) -> list[tuple[Job, MatchResult]]:
        """Load the full jobs for (a part of) a ranking."""
        jobs = self.jobs.by_ids(job_id for job_id, _ in ranking)
        return [(jobs[job_id], result) for job_id, result in ranking if job_id in jobs]

    def eligible(
        self, resume: Resume, filters: JobFilters, match_mode: MatchMode, limit: int, offset: int
    ) -> EligibleJobsResponse:
        ranking = self.rank(resume, filters, match_mode=match_mode)
        return EligibleJobsResponse(
            resume_id=resume.id,
            candidate_experience_years=Person.from_profile(resume.parsed_data).years,
            total_eligible=len(ranking),
            eligible_jobs=[
                EligibleJob(job_id=job.id, **JobDetail.model_validate(job).model_dump(), **vars(result))
                for job, result in self.with_jobs(ranking[offset:offset + limit])
            ],
        )
