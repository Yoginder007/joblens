"""Reads postings from their sources, one function per kind of source.

A reader only translates what a source sends. Which postings are kept and what their
texts say is decided in ``service.py``. Whatever can't be read raises ``SourceError``:
"no answer" must never look like "no openings".
"""
import hashlib
import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from typing import Any

import httpx

from app.core.config import get_settings
from app.domains.ingestion.portals import Portal
from app.domains.jobs.schemas import JobCreate
from app.services.job_text import clip, posted_date, strip_html
from app.services.places import INDIA, indian_cities, is_in_india

logger = logging.getLogger(__name__)


class SourceError(RuntimeError):
    """A source couldn't be read. The message never holds the address: some carry keys."""


class Refused(SourceError):
    """The source answered that it won't do it. A paid search then costs nothing."""


@dataclass
class Reading:
    jobs: list[JobCreate] = field(default_factory=list)
    skipped: int = 0  # records we couldn't use
    # Everything the source has. Only then a job that is missing here is closed.
    complete: bool = False
    problem: str | None = None  # a part that couldn't be read


def read(portal: Portal) -> Reading:
    return _READERS[portal.reader](portal)


# ── Helpers ──────────────────────────────────────────────────────────────────

# Large boards send all their postings, with texts, in one answer.
_TIMEOUT_S = 45.0
_PAUSES_S = (3, 15)  # before a second and a third try


def _get(source: str, url: str, **options: Any) -> Any:
    """Reading can be repeated, so a short failure doesn't cost the whole source."""
    for pause in _PAUSES_S:
        try:
            return _request(source, "GET", url, **options)
        except Refused:
            raise
        except SourceError as problem:
            logger.info("%s, trying again in %d s", problem, pause)
        time.sleep(pause)
    return _request(source, "GET", url, **options)


def _request(source: str, method: str, url: str, **options: Any) -> Any:
    try:
        answer = httpx.request(method, url, timeout=_TIMEOUT_S, **options)
    except httpx.HTTPError as problem:
        raise SourceError(f"{source}: {type(problem).__name__}") from None
    if answer.status_code >= 300:
        busy = answer.status_code >= 500 or answer.status_code == 429
        raise (SourceError if busy else Refused)(f"{source}: HTTP {answer.status_code}")
    try:
        return answer.json()
    except ValueError:
        raise SourceError(f"{source}: the answer isn't JSON") from None


def _list(source: str, answer: Any, name: str | None = None) -> list[dict]:
    items = answer.get(name) if name and isinstance(answer, dict) else answer
    if not isinstance(items, list):
        raise SourceError(f"{source}: the answer has another form than before")
    return items


def _translate(items: Iterable[dict], to_job: Callable[[dict], JobCreate], **more: Any) -> Reading:
    """One strange record must not cost all the others."""
    reading = Reading(**more)
    for item in items:
        try:
            reading.jobs.append(to_job(item))
        except (KeyError, TypeError, AttributeError, ValueError) as problem:  # also Pydantic's
            reading.skipped += 1
            logger.info("Skipped a record: %s", str(problem).splitlines()[0])
    return reading


def _line(value: Any, length: int = 255) -> str:
    return clip(" ".join(str(value or "").split()), length)


def _id(value: Any) -> str:
    if value in (None, ""):
        raise ValueError("no id")
    return str(value)


def _own_link(url: str, own_id: str) -> str:
    """A board's link must lead to this very posting, not to its list of openings."""
    if own_id not in url:
        raise ValueError("the link doesn't lead to a posting")
    return url


def _pay(value: Any) -> float | None:
    """A plain number. "₹12,00,000 a year" is left out instead of guessed at."""
    try:
        return float(value) or None
    except (TypeError, ValueError):
        return None


# ── Boards of single companies ───────────────────────────────────────────────

_PLACE_IN_TEXT = re.compile(r"^\W*(?:available |office |job )?locations?\W*[:\-–]\s*(.{2,90})", re.I | re.M)


def _greenhouse(portal: Portal) -> Reading:
    def to_job(job: dict) -> JobCreate:
        own_id = _id(job["id"])
        text = job.get("content") or ""
        location = _line((job.get("location") or {}).get("name"))
        work_model = location
        if not is_in_india(location) and any(is_in_india(office.get("name")) for office in job.get("offices") or []):
            # Some write "Hybrid" or "N/A" here. Then only the office says it is in India.
            named = _PLACE_IN_TEXT.search(strip_html(text))
            location = ", ".join([*indian_cities(named and named[1]), INDIA])
        stated = {entry.get("name"): entry.get("value") for entry in job.get("metadata") or []}
        return JobCreate(
            source_id=f"GH-{portal.board}-{own_id}", title=_line(job["title"]), company=portal.name,
            job_url=_own_link(job["absolute_url"], own_id), location=location, description=text,
            work_model=work_model, job_type=_line(stated.get("Employment Type")),
            posted_date=posted_date(job.get("first_published")),
        )

    answer = _get(
        portal.name, f"https://boards-api.greenhouse.io/v1/boards/{portal.board}/jobs", params={"content": "true"}
    )
    return _translate(_list(portal.name, answer, "jobs"), to_job, complete=True)


def _lever(portal: Portal) -> Reading:
    def to_job(job: dict) -> JobCreate:
        own_id = _id(job["id"])
        about = job.get("categories") or {}
        # The tasks and requirements are in "lists", not in the description.
        sections = [f"<h3>{part.get('text')}</h3><ul>{part.get('content')}</ul>" for part in job.get("lists") or []]
        return JobCreate(
            source_id=f"LV-{portal.board}-{own_id}", title=_line(job["text"]), company=portal.name,
            job_url=_own_link(job["hostedUrl"], own_id),
            location=_line("; ".join(about.get("allLocations") or [about.get("location") or ""])),
            description="<p></p>".join([job.get("description") or "", *sections, job.get("additional") or ""]),
            work_model=job.get("workplaceType"), job_type=about.get("commitment"),
            posted_date=posted_date(job.get("createdAt")),
        )

    answer = _get(portal.name, f"https://api.lever.co/v0/postings/{portal.board}", params={"mode": "json"})
    return _translate(_list(portal.name, answer), to_job, complete=True)


_AMAZON_PAGE = 100
# Where Amazon files its engineering jobs. The titles decide which ones we keep.
_AMAZON_CATEGORIES = [
    "Software Development", "Systems, Quality, & Security Engineering", "Operations, IT, & Support Engineering",
    "Business Intelligence", "Data Science", "Machine Learning Science", "Research Science",
    "Database Administration", "Solutions Architect",
]


def _amazon(portal: Portal) -> Reading:
    def to_job(job: dict) -> JobCreate:
        own_id = _id(job.get("id_icims"))
        text = job.get("description") or ""
        for heading, name in (("Basic", "basic_qualifications"), ("Preferred", "preferred_qualifications")):
            if job.get(name):
                text += f"<p></p><h3>{heading} qualifications</h3>{job[name]}"
        return JobCreate(
            source_id=f"AMZ-{own_id}", title=_line(job["title"]), company=portal.name,
            job_url=_own_link(f"https://www.amazon.jobs{job['job_path']}", own_id),
            location=_line(job.get("normalized_location")), description=text,
            job_type=job.get("job_schedule_type"), posted_date=posted_date(job.get("posted_date")),
        )

    found, problem, total = [], None, 1
    while len(found) < total:
        try:
            answer = _get(portal.name, "https://www.amazon.jobs/en/search.json", params={
                "country": "IND", "category[]": _AMAZON_CATEGORIES, "sort": "recent",
                "result_limit": _AMAZON_PAGE, "offset": len(found),
            })
            page = _list(portal.name, answer, "jobs")
        except SourceError as error:
            if not found:
                raise
            problem = str(error)
            break
        if not page:
            break
        found += page
        total = answer.get("hits") or 0
    return _translate(found, to_job, complete=len(found) >= total, problem=problem)


# ── Search engines ───────────────────────────────────────────────────────────

def _found_in(country: str, location: Any) -> str:
    """Small towns and "Remote" don't name their country, but the search did."""
    location = _line(location)
    if not is_in_india(country) or is_in_india(location):
        return location
    return f"{location}, {INDIA}" if location else INDIA


def _company(name: Any) -> str:
    name = _line(name)
    return name if name.lower() not in ("", "unknown") else "Company not named"


_ADZUNA_PAGES = 4
# Adzuna's own filter for companies answers HTTP 400 to nearly every name, even to "Google". So
# we look for the name in the text, and keep what the company itself has posted.
_ADZUNA_COMPANY = {"what_or": "engineer developer", "max_days_old": 60}
_CURRENCY = {"in": "INR", "us": "USD", "gb": "GBP", "ca": "CAD", "au": "AUD", "sg": "SGD", "de": "EUR", "fr": "EUR"}
_COUNTRY = {"in": INDIA}
# Adzuna marks its times as UTC, but jobs in India were "posted" up to five hours after we
# had read them. It is the time in India.
_CLOCK = {"in": timezone(timedelta(hours=5, minutes=30))}


def _adzuna(portal: Portal) -> Reading:
    """The newest software jobs, and searches for large employers without a public board."""
    settings = get_settings()

    def search(page: int, what: dict) -> list[dict]:
        address = f"https://api.adzuna.com/v1/api/jobs/{settings.ADZUNA_COUNTRY}/search/{page}"
        return _list(portal.name, _get(portal.name, address, params={
            "app_id": settings.ADZUNA_APP_ID, "app_key": settings.ADZUNA_APP_KEY,
            "results_per_page": 50, "category": "it-jobs", "sort_by": "date", **what,
        }), "results")

    def company(job: dict) -> str:
        named = job.get("company")
        return _company(named.get("display_name") if isinstance(named, dict) else None)

    def to_job(job: dict) -> JobCreate:
        # Some pay is only Adzuna's own estimate.
        stated = str(job.get("salary_is_predicted")) != "1"
        low, high = (_pay(job.get(name)) if stated else None for name in ("salary_min", "salary_max"))
        return JobCreate(
            source_id=f"ADZ-{_id(job['id'])}", title=_line(strip_html(job["title"])),
            company=company(job),
            job_url=job["redirect_url"],
            location=_found_in(_COUNTRY.get(settings.ADZUNA_COUNTRY, ""), (job.get("location") or {}).get("display_name")),
            description=job.get("description") or "",
            job_type=f"{job.get('contract_type') or ''} {job.get('contract_time') or ''}",
            salary_min=low, salary_max=high, salary_currency=_CURRENCY.get(settings.ADZUNA_COUNTRY) if low or high else None,
            posted_date=posted_date(
                str(job.get("created") or "").removesuffix("Z"), _CLOCK.get(settings.ADZUNA_COUNTRY, timezone.utc)
            ),
        )

    # If the very first search fails, Adzuna can't be reached at all: let that error through.
    newest = {"what": "software engineer"}
    found = {job.get("id"): job for job in search(1, newest)}
    searches = [(page, newest) for page in range(2, _ADZUNA_PAGES + 1)]
    searches += [(1, {"what_phrase": name, **_ADZUNA_COMPANY}) for name in settings.adzuna_target_companies]
    failed = 0
    for page, what in searches:
        try:
            jobs = search(page, what)
        except SourceError as error:
            failed += 1
            logger.warning("Adzuna, %s, page %d: %s", what, page, error)
            continue
        if name := what.get("what_phrase"):
            jobs = [job for job in jobs if re.search(rf"\b{re.escape(name)}\b", company(job), re.IGNORECASE)]
        found |= {job.get("id"): job for job in jobs}
    problem = f"{failed} of {len(searches) + 1} searches failed" if failed else None
    return _translate(found.values(), to_job, problem=problem)


_APIFY = "https://api.apify.com/v2"
_APIFY_PATIENCE_S = 600
_APIFY_FINAL = {"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"}
# The programs name the same things differently. The first one that is filled counts.
_APIFY_NAMES = {
    "id": ("id", "jobId", "jobkey", "key"),
    "title": ("title", "positionName", "jobTitle", "position"),
    "company": ("companyName", "company", "employer", "organization"),
    "location": ("location", "jobLocation", "place", "city"),
    "link": ("jobUrl", "url", "link", "applyUrl", "jobLink"),
    "text": ("descriptionHtml", "descriptionHTML", "description", "descriptionText", "jobDescription", "snippet"),
    "type": ("employmentType", "contractType", "jobType"),
    "model": ("workplaceType", "workType", "workRemoteAllowed"),
}
_APIFY_DATES = ("postingDateParsed", "publishedAt", "datePosted", "postedDate", "postedAt")


def _apify_linkedin(portal: Portal) -> Reading:
    settings = get_settings()
    return _apify(portal, settings.APIFY_LINKEDIN_ACTOR, settings.APIFY_LINKEDIN_INPUT, "LI")


def _apify_indeed(portal: Portal) -> Reading:
    settings = get_settings()
    return _apify(portal, settings.APIFY_INDEED_ACTOR, settings.APIFY_INDEED_INPUT, "IND")


def _apify(portal: Portal, actor: str, own_input: str, prefix: str) -> Reading:
    """Run a paid search on Apify and fetch what it found.

    It is billed as soon as it runs, so it gets hard limits, and its results are
    fetched even when it ends early.
    """
    settings = get_settings()
    login = {"Authorization": f"Bearer {settings.APIFY_TOKEN}"}
    try:
        search = json.loads(own_input) if own_input else _apify_default_input(settings)
    except ValueError:
        raise Refused(f"{portal.name}: APIFY_{portal.name.upper()}_INPUT isn't valid JSON") from None
    limits = {"maxItems": settings.APIFY_MAX_ITEMS, "maxTotalChargeUsd": settings.APIFY_MAX_USD, "timeout": _APIFY_PATIENCE_S}
    # Not repeated when it fails: a second search would be billed as well.
    run = _request(portal.name, "POST", f"{_APIFY}/acts/{actor}/runs", params=limits, json=search, headers=login)["data"]

    run_url = f"{_APIFY}/actor-runs/{run['id']}"
    give_up_at = time.monotonic() + _APIFY_PATIENCE_S
    while run["status"] not in _APIFY_FINAL and time.monotonic() < give_up_at:
        # Answers when the run ends, or after this many seconds.
        run = _get(portal.name, run_url, params={"waitForFinish": 30}, headers=login)["data"]
    if run["status"] not in _APIFY_FINAL:
        run = _request(portal.name, "POST", f"{run_url}/abort", headers=login)["data"]
    found = _list(portal.name, _get(
        portal.name, f"{_APIFY}/datasets/{run['defaultDatasetId']}/items",
        params={"clean": "true", "limit": settings.APIFY_MAX_ITEMS}, headers=login,
    ))
    problem = None if run["status"] == "SUCCEEDED" else f"the search ended with {run['status']}"
    return _translate(found, lambda item: _apify_job(item, prefix), problem=problem)


def _apify_default_input(settings) -> dict:
    """Understood by several programs: each takes the names it knows."""
    what, where, most = settings.APIFY_SEARCH_QUERY, settings.APIFY_SEARCH_LOCATION, settings.APIFY_MAX_ITEMS
    return {
        **dict.fromkeys(("title", "position", "keyword", "keywords", "query", "search"), what),
        **dict.fromkeys(("location", "country"), where),
        **dict.fromkeys(("maxItems", "rows", "limit", "maxResults"), most),
    }


def _apify_job(item: dict, prefix: str) -> JobCreate:
    def value(what: str) -> Any:
        found = next((item[name] for name in _APIFY_NAMES[what] if item.get(name)), None)
        if isinstance(found, dict):  # {"name": "Acme", …}
            found = found.get("displayName") or found.get("name")
        return ", ".join(map(str, found)) if isinstance(found, list) else found

    link = str(value("link") or "")
    # Without an id the link has to do, or the same job would come in anew every week.
    own_id = value("id") or hashlib.sha1(link.encode(), usedforsecurity=False).hexdigest()[:12]
    pay = item.get("salary") if isinstance(item.get("salary"), dict) else {}
    low, high = _pay(item.get("salaryMin") or pay.get("min")), _pay(item.get("salaryMax") or pay.get("max"))
    currency = str(item.get("salaryCurrency") or pay.get("currency") or "")
    return JobCreate(
        source_id=f"{prefix}-{own_id}", title=_line(value("title")), company=_company(value("company")),
        job_url=link, location=_found_in(get_settings().APIFY_SEARCH_LOCATION, value("location")),
        description=str(value("text") or ""),
        work_model="remote" if value("model") is True else value("model"), job_type=value("type"),
        salary_min=low, salary_max=high,
        salary_currency=currency if re.fullmatch(r"[A-Z]{3}", currency) and (low or high) else None,
        posted_date=next(filter(None, (posted_date(item.get(name)) for name in _APIFY_DATES)), None),
    )


_READERS: dict[str, Callable[[Portal], Reading]] = {
    "greenhouse": _greenhouse,
    "lever": _lever,
    "amazon": _amazon,
    "adzuna": _adzuna,
    "apify_linkedin": _apify_linkedin,
    "apify_indeed": _apify_indeed,
}
