import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import browse_limiter
from app.domains.jobs.filters import JobSearch
from app.domains.jobs.schemas import JobDetail, JobSearchResponse, SearchOptions
from app.domains.jobs.service import JobService

router = APIRouter(prefix="/api/jobs", tags=["Jobs"], dependencies=[Depends(browse_limiter)])


@router.get("/options", response_model=SearchOptions)
def search_options(db: Session = Depends(get_db)):
    """What the filters can offer: only values that open jobs really have."""
    return JobService(db).options()


@router.get("/search", response_model=JobSearchResponse)
def search_jobs(search: Annotated[JobSearch, Query()], db: Session = Depends(get_db)):
    """Open jobs that pass the filters, with the number of jobs for each choice."""
    return JobService(db).search(search)


@router.get("/{job_id:uuid}", response_model=JobDetail)
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db)):
    """One job with its full text. ``is_active`` is false once it is closed."""
    return JobService(db).get(job_id)
