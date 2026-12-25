import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.domains.jobs.filters import PreviousWebsite
from app.domains.jobs.schemas import JobDetail


class MatchSearch(PreviousWebsite):
    """``GET /api/jobs/eligible``"""

    resume_id: uuid.UUID
    match_mode: Literal["semantic", "direct"] = "semantic"
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0, le=100_000)


class MatchedSkillDetail(BaseModel):
    skill: str
    found_in_resume: bool


class EligibleJob(JobDetail):  # JobSummary is enough once the website of December 2026 is gone
    """A job and how well it fits."""

    job_id: uuid.UUID
    match_score: float
    # How close the texts are, in percent. null when we can't tell yet.
    semantic_similarity: float | None
    skill_match_percentage: float
    matched_skills: list[MatchedSkillDetail]
    reasoning: str


class EligibleJobsResponse(BaseModel):
    resume_id: uuid.UUID
    candidate_experience_years: float | None  # null when the résumé doesn't say
    # All of them, also those beyond ``limit``.
    total_eligible: int
    eligible_jobs: list[EligibleJob]
