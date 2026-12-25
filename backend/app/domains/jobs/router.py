from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import browse_limiter
from app.domains.jobs.filters import JobSearch
from app.domains.jobs.schemas import JobSearchResponse
from app.domains.jobs.service import JobService

router = APIRouter(prefix="/api/jobs", tags=["Jobs"], dependencies=[Depends(browse_limiter)])


class FilterOptions(BaseModel):
    locations: list[str] = []
    countries: list[str] = []
    industries: list[str] = []
    titles: list[str] = []
    companies: list[str] = []
    sources: list[str] = []
    work_models: list[str] = []
    job_types: list[str] = []
    roles: list[str] = []


@router.get("/options", response_model=FilterOptions)
def filter_options(db: Session = Depends(get_db)):
    """Distinct filter values from the live job data, for the home dropdowns."""
    return JobService(db).filter_options()


@router.get("/search", response_model=JobSearchResponse)
def search_jobs(search: Annotated[JobSearch, Query()], db: Session = Depends(get_db)):
    """Open jobs that pass the filters, with the number of jobs per filter value."""
    return JobService(db).search(search)
