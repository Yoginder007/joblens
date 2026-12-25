"""
All queries on jobs: filters, counts per filter value, and what the match score needs.
"""
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session

from app.domains.jobs.filters import JobFilters, JobSearch
from app.domains.jobs.models import Job
from app.domains.jobs.schemas import FacetCounts
from app.services.embedding import cosine_similarity
from app.services.roles import taxonomy_order

# Country → substrings that appear in job locations for that country. Lets a
# user pick a country as a "location" and get every job there. Keyed lowercase.
COUNTRY_ALIASES: dict[str, list[str]] = {
    "india": [", ind", ", india", "india", "bengaluru", "bangalore", "hyderabad",
              "pune", "chennai", "mumbai", "delhi", "noida", "gurugram", "gurgaon", "kolkata"],
    "united states": [", usa", ", united states", "california", "washington",
                      "new york", "texas", "massachusetts"],
    "usa": [", usa", ", united states"],
    "united kingdom": [", uk", ", gbr", "london", "england"],
    "uk": [", uk", ", gbr", "london"],
    "canada": [", can", ", canada", "toronto", "vancouver", "calgary"],
    "germany": ["germany", "berlin"],
    "remote": ["remote"],
}

# Countries offered in the location dropdown (prefixed so the UI can group them).
COUNTRY_OPTIONS = ["India", "United States", "United Kingdom", "Canada", "Germany", "Remote"]

# Most jobs that are scored for one person at a time, newest first. Far above today's
# catalogue; it only keeps a much larger one from filling the memory.
MAX_SCORED = 3000


class JobToScore(NamedTuple):
    """The few columns that a match score needs, without the long texts."""

    id: uuid.UUID
    skills: list[str]
    required_years: int
    similarity: float | None  # cosine, None when the job or the résumé has no vector


class JobRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Filtering ──────────────────────────────────────────────────────────
    def _apply(self, stmt: Select, f: JobFilters) -> Select:
        stmt = stmt.where(Job.is_active.is_(True))
        if f.q:
            like = f"%{f.q.lower()}%"
            stmt = stmt.where(
                or_(func.lower(Job.title).like(like), func.lower(Job.description).like(like))
            )
        # A country name stands for all its spellings, so "India" also finds "…, IND".
        if f.location:
            patterns: list[str] = []
            for place in f.location:
                patterns.extend(COUNTRY_ALIASES.get(place.lower(), [place]))
            stmt = stmt.where(or_(*[Job.location.ilike(f"%{p}%") for p in patterns]))
        if f.work_model:
            stmt = stmt.where(func.lower(Job.work_model) == f.work_model.lower())
        if f.salary_min is not None:
            stmt = stmt.where(or_(Job.salary_max >= f.salary_min, Job.salary_max.is_(None)))
        if f.salary_max is not None:
            stmt = stmt.where(or_(Job.salary_min <= f.salary_max, Job.salary_min.is_(None)))
        if f.experience_min > 0:
            stmt = stmt.where(Job.required_experience_years >= f.experience_min)
        # NB: max of 0 is a real filter ("Fresher" — only jobs requiring 0 years),
        # so only None means "no upper bound".
        if f.experience_max is not None:
            stmt = stmt.where(Job.required_experience_years <= f.experience_max)
        if f.posted_within_days is not None:
            cutoff = datetime.now(timezone.utc) - timedelta(days=f.posted_within_days)
            stmt = stmt.where(self._posted_col() >= cutoff)
        if f.industry:
            stmt = stmt.where(func.lower(Job.industry) == f.industry.lower())
        if f.job_type:
            stmt = stmt.where(func.lower(Job.job_type) == f.job_type.lower())
        if f.roles:
            stmt = stmt.where(Job.role_category.in_(f.roles))
        if f.sources:
            stmt = stmt.where(func.lower(Job.source).in_([s.lower() for s in f.sources]))
        if f.companies:
            stmt = stmt.where(Job.company.in_(f.companies))
        return stmt

    @staticmethod
    def _posted_col():
        """When the job was posted. Sources that report no date fall back to the
        first time we saw the job — the closest honest answer, and the same date
        the job card shows. (``last_seen_at`` only says "still open" and moves on
        every refresh, so it must not drive "posted within" filters.)"""
        return func.coalesce(Job.posted_date, Job.scraped_at)

    def count(self, f: JobFilters) -> int:
        stmt = self._apply(select(func.count()).select_from(Job), f)
        return int(self.db.scalar(stmt) or 0)

    def search(self, f: JobSearch) -> list[Job]:
        # Every sort ends on the primary key: a refresh stamps hundreds of rows
        # with the same time, and without a unique last key the order of ties can
        # change between queries, so paging would repeat some jobs and skip others.
        stmt = self._apply(select(Job), f)
        if f.sort_by == "salary":
            stmt = stmt.order_by(Job.salary_max.desc().nullslast(), Job.id)
        elif f.sort_by == "relevance" and f.q:
            # Title hits rank above description-only hits, then newest first.
            title_hit = case(
                (func.lower(Job.title).like(f"%{f.q.lower()}%"), 0), else_=1
            )
            stmt = stmt.order_by(title_hit.asc(), self._posted_col().desc(), Job.id)
        else:
            stmt = stmt.order_by(self._posted_col().desc(), Job.id)
        return list(self.db.scalars(stmt.offset(f.offset).limit(f.limit)))

    def by_ids(self, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Job]:
        return {job.id: job for job in self.db.scalars(select(Job).where(Job.id.in_(list(ids))))}

    def to_score(
        self, f: JobFilters, max_years: int, embedding, since: datetime | None = None
    ) -> list[JobToScore]:
        """Every job that passes the filters and asks for at most ``max_years``.

        ``since`` leaves out jobs that were already there at that time.
        """
        has_vector = embedding is not None and len(embedding) > 0
        on_postgres = self.db.bind.dialect.name == "postgresql"
        columns = [Job.id, Job.technical_skills, Job.required_experience_years]
        if has_vector:
            # Exact distances for all of them. Sorting by distance here would bring in the
            # vector index, which looks at 40 jobs and applies the filters afterwards.
            columns.append(Job.embedding.cosine_distance(embedding) if on_postgres else Job.embedding)

        stmt = self._apply(select(*columns), f).where(Job.required_experience_years <= max_years)
        if since is not None:
            stmt = stmt.where(Job.scraped_at > since)
        stmt = stmt.order_by(self._posted_col().desc(), Job.id).limit(MAX_SCORED)

        def similarity(last) -> float | None:
            if not has_vector or last is None:
                return None
            return 1.0 - float(last) if on_postgres else cosine_similarity(embedding, last)

        return [JobToScore(row[0], row[1] or [], row[2] or 0, similarity(row[-1])) for row in self.db.execute(stmt)]

    # ── Facets (aggregated in SQL, not in Python) ────────────────────────────
    def facets(self, f: JobFilters) -> FacetCounts:
        def grouped(column) -> dict[str, int]:
            stmt = self._apply(select(column, func.count()).group_by(column), f)
            return {str(k): int(c) for k, c in self.db.execute(stmt).all() if k is not None}

        exp_col = func.coalesce(Job.required_experience_years, 0)
        bucket = case(
            (exp_col <= 2, "0-2 years"),
            (exp_col <= 5, "3-5 years"),
            (exp_col <= 8, "6-8 years"),
            else_="9+ years",
        )
        exp_stmt = self._apply(select(bucket.label("b"), func.count()).group_by("b"), f)
        exp_ranges = {str(k): int(c) for k, c in self.db.execute(exp_stmt).all()}

        # Single pass: one conditional SUM per bucket instead of 5 COUNT queries.
        now = datetime.now(timezone.utc)
        posted_at = self._posted_col()
        buckets = (("24h", 1), ("3d", 3), ("7d", 7), ("14d", 14), ("30d", 30))
        cols = [
            func.sum(case((posted_at >= now - timedelta(days=d), 1), else_=0)).label(label)
            for label, d in buckets
        ]
        row = self.db.execute(self._apply(select(*cols), f)).one()
        posted = {label: int(getattr(row, label) or 0) for label, _ in buckets}

        return FacetCounts(
            work_model=grouped(Job.work_model),
            experience_ranges=exp_ranges,
            industries=grouped(Job.industry),
            job_types=grouped(Job.job_type),
            posted_within=posted,
            sources=grouped(Job.source),
            roles=grouped(Job.role_category),
        )

    # ── Distinct filter options (for UI dropdowns) ───────────────────────────
    def filter_options(self) -> dict[str, list[str]]:
        """Distinct, non-null values across active jobs — feeds the home dropdowns
        so users pick only values that actually return results."""
        def distinct(column, limit: int = 200) -> list[str]:
            stmt = (
                select(column)
                .where(Job.is_active.is_(True), column.isnot(None), column != "")
                .distinct()
                .order_by(column)
                .limit(limit)
            )
            return [str(v) for v in self.db.scalars(stmt) if v]

        # Offer countries first in the location list (so users can pick a whole
        # country), followed by the specific cities present in the data.
        return {
            "locations": distinct(Job.location),
            "countries": list(COUNTRY_OPTIONS),
            "industries": distinct(Job.industry),
            "titles": distinct(Job.title),
            "companies": distinct(Job.company),
            "sources": distinct(Job.source),
            "work_models": distinct(Job.work_model),
            "job_types": distinct(Job.job_type),
            # Taxonomy buckets present in the data, in canonical display order.
            "roles": taxonomy_order(distinct(Job.role_category)),
        }
