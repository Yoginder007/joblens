import time

from sqlalchemy.orm import Session

from app.domains.jobs.filters import JobSearch
from app.domains.jobs.repository import JobRepository
from app.domains.jobs.schemas import JobResponse, JobSearchResponse

# The option catalogue only changes when ingestion runs, but every visitor's
# filter UI requests it — cache the 9 DISTINCT queries for a few minutes.
# Ingestion calls ``invalidate_options_cache()`` after each run.
_OPTIONS_TTL_S = 300.0
_options_cache: dict = {"at": 0.0, "data": None}


def invalidate_options_cache() -> None:
    _options_cache["data"] = None
    _options_cache["at"] = 0.0


class JobService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = JobRepository(db)

    def search(self, search: JobSearch) -> JobSearchResponse:
        return JobSearchResponse(
            total=self.repo.count(search),
            jobs=[JobResponse.model_validate(job) for job in self.repo.search(search)],
            facets=self.repo.facets(search) if search.include_facets else None,
        )

    def filter_options(self) -> dict[str, list[str]]:
        now = time.monotonic()
        if _options_cache["data"] is not None and now - _options_cache["at"] < _OPTIONS_TTL_S:
            return _options_cache["data"]
        data = self.repo.filter_options()
        _options_cache.update(data=data, at=now)
        return data
