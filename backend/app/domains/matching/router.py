from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.core.ratelimit import match_limiter
from app.domains.candidates.dependencies import CurrentCandidate
from app.domains.matching.schemas import EligibleJobsResponse, MatchSearch
from app.domains.matching.service import MatchingService
from app.domains.resumes.service import ResumeService

router = APIRouter(prefix="/api/jobs", tags=["Matching"], dependencies=[Depends(match_limiter)])


@router.get("/eligible", response_model=EligibleJobsResponse)
def get_eligible(
    candidate: CurrentCandidate, search: Annotated[MatchSearch, Query()], db: Session = Depends(get_db)
):
    """The jobs that fit a résumé and the filters, best match first."""
    resume = ResumeService(db).get_owned(search.resume_id, candidate.id)
    if resume.status != "ready":
        raise ConflictError(f"Resume is not ready (status: {resume.status})")
    return MatchingService(db).eligible(resume, search, search.match_mode, search.limit, search.offset)
