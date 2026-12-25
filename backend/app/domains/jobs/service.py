import time
import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.domains.jobs.filters import JobFilters, JobSearch
from app.domains.jobs.models import Job
from app.domains.jobs.repository import JobRepository
from app.domains.jobs.schemas import JobDetail, JobSearchResponse, PlaceOption, SearchOptions
from app.services.places import other_names
from app.services.roles import taxonomy_order

# Every visitor asks for the options, but they only change with a refresh. In case
# another process does that, they are read again after a few minutes.
_OPTIONS_FOR_S = 300
_options: tuple[float, SearchOptions] | None = None

_MOST_KEYWORDS = 200


def forget_options() -> None:
    """Call it when jobs have changed."""
    global _options
    _options = None


class JobService:
    def __init__(self, db: Session):
        self.repo = JobRepository(db)

    def get(self, job_id: uuid.UUID) -> Job:
        """Also a closed one, so that an old link still says what the job was."""
        job = self.repo.get(job_id)
        if job is None:
            raise NotFoundError("Job not found")
        return job

    def search(self, search: JobSearch) -> JobSearchResponse:
        jobs = [JobDetail.model_validate(job) for job in self.repo.search(search)]
        if not search.include_facets:
            return JobSearchResponse(total=self.repo.count(search), jobs=jobs)
        total, facets = self.repo.count_values(search)
        return JobSearchResponse(total=total, jobs=jobs, facets=facets)

    def options(self) -> SearchOptions:
        global _options
        if _options is None or time.monotonic() - _options[0] > _OPTIONS_FOR_S:
            _options = time.monotonic(), self._read_options()
        return _options[1]

    def _read_options(self) -> SearchOptions:
        total, counts = self.repo.count_values(JobFilters())
        skills = [skill for skill, jobs in self.repo.count_skills().most_common(_MOST_KEYWORDS) if jobs > 1]
        return SearchOptions(
            total=total,
            places=[
                PlaceOption(name=place, also=other_names(place), jobs=jobs)
                for place, jobs in self.repo.count_by_place().items()
            ],
            companies=sorted(self.repo.count_by_company(), key=str.lower),
            keywords=skills,
            sources=sorted(counts.sources, key=str.lower),
            roles=taxonomy_order(list(counts.roles)),
            work_models=sorted(counts.work_model),
            job_types=sorted(counts.job_types),
            locations=self.repo.distinct(Job.location),
            titles=self.repo.distinct(Job.title),
        )
