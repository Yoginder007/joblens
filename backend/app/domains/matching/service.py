"""
How well a job fits a person: first the experience it asks for, then a score from
text similarity and shared skills.

``calculate_match`` is plain Python without a database. ``MatchingService`` runs it
on every job that passes the filters.
"""
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domains.jobs.filters import JobFilters
from app.domains.jobs.models import Job
from app.domains.jobs.repository import JobRepository
from app.domains.matching.schemas import EligibleJobsResponse, EligibleJobSummary
from app.domains.resumes.models import Resume
from app.services.skills import display_name, normalize_skill, normalize_skills


@dataclass
class MatchResult:
    match_score: float = 0.0
    hard_filter_passed: bool = False
    semantic_similarity: float = 0.0
    skill_match_percentage: float = 0.0
    matched_skills: list[dict] = field(default_factory=list)
    reasoning: str = ""


def resume_skills(profile: dict) -> set[str]:
    """The skills of a résumé, each in one spelling ("JS" and "javascript" are the same)."""
    skills: set[str] = set()
    for group in profile.get("technical_skills") or []:
        if isinstance(group, dict):
            skills |= normalize_skills(group.get("skills", []))
        elif isinstance(group, str):
            skills.add(normalize_skill(group))
    return skills


def calculate_match(
    skills: set[str],
    years: int,
    job_skills: list[str],
    required_years: int,
    similarity: float | None = None,
    match_mode: str = "semantic",
) -> MatchResult:
    """Score one job for one person.

    ``similarity`` is the cosine of the two vectors, None when one is missing.
    ``match_mode``: "semantic" mixes similarity and shared skills, "direct" looks
    at the skills only.
    """
    settings = get_settings()
    result = MatchResult()

    if years < required_years:
        result.reasoning = f"Insufficient experience: {years}y < required {required_years}y"
        return result
    result.hard_filter_passed = True

    result.semantic_similarity = 50.0 if similarity is None else max(0.0, (similarity + 1.0) / 2.0 * 100.0)

    wanted = list(dict.fromkeys(normalize_skill(s) for s in job_skills))  # each once, in the job's order
    matched = [s for s in wanted if s in skills]
    missing = [s for s in wanted if s not in skills]
    result.skill_match_percentage = len(matched) / len(wanted) * 100 if wanted else 100.0
    result.matched_skills = [
        {"skill": display_name(s), "found_in_resume": s in skills, "required": True} for s in matched + missing
    ]

    if match_mode == "direct":
        # The job already passed the person's filters, so shared skills are a bonus.
        result.match_score = 70.0 + 0.30 * result.skill_match_percentage if wanted else 85.0
    elif not wanted:
        result.match_score = result.semantic_similarity
    else:
        result.match_score = (
            result.semantic_similarity * settings.SEMANTIC_WEIGHT
            + result.skill_match_percentage * settings.SKILL_WEIGHT
        )

    if not wanted:
        note = "no specific skills required"
    elif matched and missing:
        note = (
            f"you have {len(matched)}/{len(wanted)} required skills ({_first_three(matched)}); "
            f"missing {_first_three(missing)}"
        )
    elif matched:
        note = f"you have all {len(matched)} required skills"
    else:
        note = f"none of the {len(wanted)} required skills found on your résumé"

    if match_mode == "direct":
        result.reasoning = f"{result.match_score:.0f}% — matches your filters; {note}."
    else:
        result.reasoning = (
            f"{result.match_score:.0f}% overall — semantic relevance {result.semantic_similarity:.0f}%, "
            f"skill match {result.skill_match_percentage:.0f}% ({note})."
        )
    return result


def _first_three(skills: list[str]) -> str:
    return ", ".join(display_name(s) for s in skills[:3]) + ("…" if len(skills) > 3 else "")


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
        match_mode: str = "semantic",
        min_score: float = 0.0,
        since: datetime | None = None,
        leave_out: Collection[uuid.UUID] = (),
    ) -> Ranking:
        """Every job that fits the person and the filters, best first.

        All of them get their score before anything is cut off. The newest jobs, or
        the nearest by text, are often not the best ones.
        """
        profile = resume.parsed_data or {}
        years = profile.get("total_years_experience") or 0
        skills = resume_skills(profile)
        ranking: Ranking = []
        for job in self.jobs.to_score(filters, years, resume.embedding, since):
            if job.id in leave_out:
                continue
            result = calculate_match(skills, years, job.skills, job.required_years, job.similarity, match_mode)
            if result.match_score >= min_score:
                ranking.append((job.id, result))
        ranking.sort(key=lambda match: match[1].match_score, reverse=True)
        return ranking

    def with_jobs(self, ranking: Ranking) -> list[tuple[Job, MatchResult]]:
        """Load the full jobs for (a part of) a ranking."""
        jobs = self.jobs.by_ids(job_id for job_id, _ in ranking)
        return [(jobs[job_id], result) for job_id, result in ranking if job_id in jobs]

    def eligible(
        self, resume: Resume, filters: JobFilters, match_mode: str, limit: int, offset: int
    ) -> EligibleJobsResponse:
        ranking = self.rank(resume, filters, match_mode=match_mode)
        return EligibleJobsResponse(
            resume_id=resume.id,
            candidate_experience_years=(resume.parsed_data or {}).get("total_years_experience") or 0,
            total_eligible=len(ranking),
            eligible_jobs=[
                EligibleJobSummary(
                    job_id=job.id, title=job.title, company=job.company, location=job.location,
                    description=job.description, source=job.source,
                    required_experience_years=job.required_experience_years or 0,
                    technical_skills=job.technical_skills, job_url=job.job_url,
                    match_score=result.match_score, reasoning=result.reasoning,
                    semantic_similarity=result.semantic_similarity,
                    skill_match_percentage=result.skill_match_percentage,
                    matched_skills=result.matched_skills,
                    work_model=job.work_model, industry=job.industry, job_type=job.job_type,
                    role_category=job.role_category,
                )
                for job, result in self.with_jobs(ranking[offset:offset + limit])
            ],
        )
