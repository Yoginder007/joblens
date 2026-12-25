import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, computed_field


class JobSummary(BaseModel):
    """What a list shows. A fact that the posting doesn't state is null."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company: str
    location: str | None
    summary: str | None
    role_category: str | None
    technical_skills: list[str]
    required_experience_years: int | None
    work_model: str | None
    job_type: str | None
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    source: str
    job_url: str | None
    posted_date: datetime | None
    scraped_at: datetime  # first seen by us
    is_active: bool


class JobDetail(JobSummary):
    description: str


Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Name = Annotated[Line, Field(min_length=1)]
Pay = Annotated[Decimal, Field(gt=0, lt=10_000_000_000, decimal_places=2)]
Moment = Annotated[datetime, AfterValidator(lambda moment: moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc))]


class JobCreate(BaseModel):
    """A posting as its source describes it. What the text says (skills, years, role …)
    is read by us, in the same way for every source."""

    source_id: Name
    title: Name
    company: Name
    # No "javascript:" links: they end up behind a button.
    job_url: Annotated[str, StringConstraints(max_length=512, pattern=r"^https?://\S+$")]
    location: Line | None = None
    description: str = ""  # text or HTML
    work_model: str | None = None  # in the source's own words, for example "Fully remote"
    job_type: str | None = None
    salary_min: Pay | None = None
    salary_max: Pay | None = None
    salary_currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    posted_date: Moment | None = None


class FacetCounts(BaseModel):
    """Number of jobs for each choice in a filter."""

    work_model: dict[str, int] = {}
    job_types: dict[str, int] = {}
    roles: dict[str, int] = {}
    sources: dict[str, int] = {}
    experience: dict[str, int] = {}  # years → jobs, and "unknown"
    posted_within: dict[str, int] = {}

    # For the website until December 2026. Remove both once that version is gone.
    industries: dict[str, int] = {}

    @computed_field
    @property
    def experience_ranges(self) -> dict[str, int]:
        ranges = {"0-2 years": (0, 2), "3-5 years": (3, 5), "6-8 years": (6, 8), "9+ years": (9, 99)}
        return {
            name: sum(jobs for years, jobs in self.experience.items() if years.isdigit() and low <= int(years) <= high)
            for name, (low, high) in ranges.items()
        }


class JobSearchResponse(BaseModel):
    total: int
    jobs: list[JobDetail]  # JobSummary is enough once the website of December 2026 is gone
    facets: FacetCounts | None = None


class PlaceOption(BaseModel):
    name: str
    also: tuple[str, ...]  # other names of this city, for the search field
    jobs: int


class SearchOptions(BaseModel):
    """What the open jobs offer to choose from."""

    total: int
    places: list[PlaceOption]  # most jobs first
    companies: list[str]
    keywords: list[str]  # for suggestions, most common first
    sources: list[str]
    roles: list[str]
    work_models: list[str]
    job_types: list[str]

    # For the website until December 2026. Remove them once that version is gone.
    locations: list[str] = []
    countries: list[str] = ["India", "Remote"]
    industries: list[str] = []
    titles: list[str] = []
