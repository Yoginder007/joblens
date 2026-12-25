"""What a person can narrow jobs down by.

Search, matches and alerts share this one model, so none of them can forget a
filter. In a web address, lists repeat their name: ``?location=Pune&location=Remote``.
"""
import re
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

# Postgres can't store or look for a zero character.
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^\x00]*$")]


def _without_blanks(values: list[str]) -> list[str]:
    return [value for value in values if value]


# Any one of these has to fit.
Choices = Annotated[list[Text], Field(max_length=50), AfterValidator(_without_blanks)]


class JobFilters(BaseModel):
    # A misspelled filter is refused. Ignoring it would show jobs nobody asked for.
    model_config = ConfigDict(extra="forbid")

    q: Text | None = None
    location: Choices = []
    work_model: Text | None = None
    job_type: Text | None = None
    roles: Choices = []
    sources: Choices = []
    companies: Choices = []
    experience_min: int = Field(0, ge=0, le=50)
    # 0 is a real limit ("Fresher"), None means "no limit".
    experience_max: int | None = Field(None, ge=0, le=50)
    # Also the jobs that don't say how many years they ask for.
    experience_unknown: bool = False
    posted_within_days: int | None = Field(None, ge=1, le=365)
    salary_min: int | None = Field(None, ge=0, le=1_000_000_000)
    salary_max: int | None = Field(None, ge=0, le=1_000_000_000)

    def describe(self) -> str:
        """The filters in a few words, for example "python, Backend, Pune, remote"."""
        parts = [
            self.q, *self.roles, *self.location, self.work_model, self.job_type, *self.sources, *self.companies,
        ]
        if self.experience_max is not None:
            parts.append(f"{self.experience_min}–{self.experience_max} years")
        elif self.experience_min:
            parts.append(f"{self.experience_min}+ years")
        if self.posted_within_days:
            days = self.posted_within_days
            parts.append(f"posted in the last {days} days" if days > 1 else "posted in the last 24 hours")
        return ", ".join(part for part in parts if part)


class PreviousWebsite(JobFilters):
    """Also understands how the website asked until December 2026: other names for
    two filters, and lists joined with commas. Remove it once that version is gone."""

    @model_validator(mode="before")
    @classmethod
    def _translate(cls, data: dict[str, Any]) -> dict[str, Any]:
        data = dict(data)
        data.pop("industry", None)  # no source ever said it, so no job had one
        for old, new in {"title_keyword": "q", "max_experience": "experience_max"}.items():
            if old in data:
                data[new] = data.pop(old)
        for name in ("location", "roles", "sources", "companies"):
            if len(data.get(name) or []) == 1:  # "Delhi, India,Pune": places keep their own comma and space
                data[name] = re.split(r",(?! )", data[name][0])
        return data


class JobSearch(PreviousWebsite):
    """``GET /api/jobs/search``"""

    sort_by: Literal["date", "relevance", "salary"] = "date"
    include_facets: bool = True
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=100_000)
