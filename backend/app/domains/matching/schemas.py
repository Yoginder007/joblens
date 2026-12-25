import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.domains.jobs.filters import PreviousWebsite


class MatchSearch(PreviousWebsite):
    """``GET /api/jobs/eligible``"""

    resume_id: uuid.UUID
    match_mode: Literal["semantic", "direct"] = "semantic"
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0, le=100_000)


class MatchedSkillDetail(BaseModel):
    skill: str
    found_in_resume: bool
    required: bool


class EligibleJobSummary(BaseModel):
    job_id: uuid.UUID
    title: str
    company: str
    description: str | None = None
    location: str | None = None
    required_experience_years: int
    technical_skills: list[str] | None = None
    job_url: str | None = None
    source: str | None = None
    match_score: float
    reasoning: str
    semantic_similarity: float = 0.0
    skill_match_percentage: float = 0.0
    matched_skills: list[MatchedSkillDetail] = []
    work_model: str | None = None
    industry: str | None = None
    job_type: str | None = None
    role_category: str | None = None


class EligibleJobsResponse(BaseModel):
    resume_id: uuid.UUID
    candidate_experience_years: int
    # All of them, also those beyond ``limit``.
    total_eligible: int
    eligible_jobs: list[EligibleJobSummary]
