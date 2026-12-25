"""The refresh: asks the sources for their postings, saves them, and closes what is gone.

Each refresh is a row in ``scrape_runs``. That row is the lock against a second one at
the same time, the progress report, and what keeps the paid searches a week apart.
"""
import logging
import re
import threading
import time
import uuid
from collections.abc import Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ConflictError
from app.domains.candidates.service import delete_old_visits
from app.domains.ingestion.facts import read_facts
from app.domains.ingestion.models import ScrapeRun
from app.domains.ingestion.portals import PORTALS, Portal, portals_by_tier
from app.domains.ingestion.scrapers import Reading, Refused, SourceError, read
from app.domains.jobs.models import Job, JobPlace
from app.domains.jobs.schemas import JobCreate
from app.domains.jobs.service import forget_options
from app.domains.matching import vectors
from app.services.job_text import clip, strip_html
from app.services.places import is_in_india
from app.services.roles import OTHER, classify_role

logger = logging.getLogger(__name__)

# Paid searches run once a week. GitHub starts them up to a few hours early or late.
PAID_EVERY = timedelta(days=6)
# Without a finished refresh for so long, the server starts one by itself.
OVERDUE_AFTER = timedelta(days=2)
# A running refresh reports at least this often, so a longer silence means that its
# server was stopped.
_REPORT_EVERY_S = 20
_SILENCE = timedelta(minutes=3)
# Search engines only show the newest jobs. One they haven't shown for so long is closed.
_CLOSED_AFTER = timedelta(days=30)
# Read at the same time. More answers at once would fill the memory of a small server.
_AT_ONCE = 3
# Of longer lists, the newest jobs are kept.
_MOST_PER_BOARD = 500
MOST_AT_ONCE = 300


# ── Starting ─────────────────────────────────────────────────────────────────

def start(db: Session, portals: Iterable[Portal], tier: str, force: bool = False) -> tuple[ScrapeRun | None, list[str]]:
    """Refresh these sources in the background. See ``begin`` for the answer."""
    run, too_early = begin(db, portals, tier, force)
    if run and get_settings().CELERY_TASK_ALWAYS_EAGER:
        threading.Thread(target=refresh, args=(run.id,), name="refresh", daemon=True).start()
    elif run:
        from app.workers.tasks import refresh_jobs

        refresh_jobs.delay(str(run.id))
    return run, too_early


def begin(db: Session, portals: Iterable[Portal], tier: str, force: bool = False) -> tuple[ScrapeRun | None, list[str]]:
    """Note down a new refresh, for ``refresh`` to carry out.

    Returns it and the paid sources that were searched less than a week ago. Those are
    left out unless ``force`` is set. The first part is None when nothing remains.
    """
    now = datetime.now(timezone.utc)
    portals = [portal for portal in portals if portal.is_set_up]
    searched = db.scalar(select(ScrapeRun.id).where(ScrapeRun.paid, ScrapeRun.run_at > now - PAID_EVERY).limit(1))
    too_early = [portal.name for portal in portals if portal.costs_money] if searched and not force else []
    names = [portal.name for portal in portals if portal.name not in too_early]
    if not names:
        return None, too_early

    db.execute(
        update(ScrapeRun)
        .where(ScrapeRun.state == "running", func.coalesce(ScrapeRun.heartbeat_at, ScrapeRun.run_at) < now - _SILENCE)
        .values(state="failed", finished_at=now)
    )
    # Noted as paid beforehand: if the server stops in the middle, the bill comes anyway.
    run = ScrapeRun(
        tier=tier, companies=names, paid=any(PORTALS[name].costs_money for name in names), state="running", run_at=now
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A refresh is running already.") from None
    return run, too_early


def latest(db: Session) -> ScrapeRun | None:
    return db.scalar(select(ScrapeRun).order_by(ScrapeRun.run_at.desc()).limit(1))


def is_silent(run: ScrapeRun) -> bool:
    """It says "running", but its server was stopped."""
    reported = run.heartbeat_at or run.run_at
    if reported.tzinfo is None:  # SQLite drops the time zone
        reported = reported.replace(tzinfo=timezone.utc)
    return run.state == "running" and datetime.now(timezone.utc) - reported > _SILENCE


def catch_up(wait_s: float = 60) -> None:
    """After a server start: refresh if that is overdue, otherwise only tidy up.

    Nobody else would notice that the timer has stopped. GitHub switches it off in a
    repository without changes.
    """
    time.sleep(wait_s)  # first serve the visitor who woke the server
    try:
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            all_free = [ScrapeRun.tier.in_(("free", "all"))]
            done = db.scalar(select(func.count()).where(*all_free, ScrapeRun.state == "done", ScrapeRun.run_at > now - OVERDUE_AFTER))
            # If a refresh is what stops the server, it must not try again at every start.
            tried = db.scalar(select(func.count()).where(*all_free, ScrapeRun.run_at > now - timedelta(hours=1)))
            overdue = get_settings().auto_refresh and not done and not tried
            run = begin(db, portals_by_tier("free"), "free")[0] if overdue else None
            run_id = run.id if run else None
        if run_id:
            refresh(run_id)
        else:
            _tidy_up()
    except ConflictError:
        pass  # another server is at it
    except Exception:  # noqa: BLE001
        logger.exception("Catching up after the start failed")


# ── The refresh ──────────────────────────────────────────────────────────────

def refresh(run_id: uuid.UUID) -> None:
    """Carry out a refresh that ``begin`` has noted down.

    Each source gets its own short transaction, so no connection waits for the network
    and a source that fails doesn't harm the others.
    """
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        # Celery can deliver a task twice. A paid search must not run twice.
        claimed = db.execute(
            update(ScrapeRun)
            .where(ScrapeRun.id == run_id, ScrapeRun.state == "running", ScrapeRun.heartbeat_at.is_(None))
            .values(heartbeat_at=now)
        ).rowcount
        names = db.scalar(select(ScrapeRun.companies).where(ScrapeRun.id == run_id))
        db.commit()
    if not claimed:
        return

    results: list[dict] = []
    state = "failed"
    try:
        with ThreadPoolExecutor(_AT_ONCE, thread_name_prefix="source") as readers:
            open_ones = {readers.submit(read, PORTALS[name]): PORTALS[name] for name in names}
            while open_ones:
                finished, _ = wait(open_ones, timeout=_REPORT_EVERY_S, return_when=FIRST_COMPLETED)
                for future in finished:
                    results.append(_save_reading(open_ones.pop(future), future, now))
                    _report(run_id, results=results)
                _report(run_id)
        if any(result["read"] for result in results):
            _look_again(run_id, now)
            state = "done"
    except Exception:  # noqa: BLE001
        logger.exception("The refresh stopped")
    finally:
        free = {result["source"] for result in results if not result["billed"]}
        paid = any(PORTALS[name].costs_money and name not in free for name in names)
        _report(run_id, results=results, state=state, paid=paid, finished_at=datetime.now(timezone.utc))
        forget_options()
    logger.info("Refresh %s: %s", state, results)
    _tidy_up()


def _tidy_up() -> None:
    """After each refresh, and after a server start without one."""
    delete_old_visits()
    vectors.repair()  # can take hours


def _report(run_id: uuid.UUID, **values) -> None:
    with SessionLocal() as db:
        db.execute(update(ScrapeRun).where(ScrapeRun.id == run_id).values(heartbeat_at=datetime.now(timezone.utc), **values))
        db.commit()


def _save_reading(portal: Portal, future: Future[Reading], now: datetime) -> dict:
    """Save what one source has sent, and say in a few numbers how that went."""
    result = {
        "source": portal.name, "read": 0, "found": 0, "inserted": 0, "updated": 0, "closed": 0, "skipped": 0,
        "problem": None, "billed": portal.costs_money,
    }
    try:
        reading = future.result()
        result.update(read=len(reading.jobs) + reading.skipped, skipped=reading.skipped, problem=reading.problem)
        with SessionLocal() as db:
            result.update(save_jobs(
                db, portal.name, _that_fit(portal, reading.jobs), now,
                # An empty board is more often a mistake than the truth, and a job that we
                # couldn't read may still be open.
                complete=reading.complete and bool(reading.jobs) and not reading.skipped,
                most=_MOST_PER_BOARD if portal.is_board else MOST_AT_ONCE,
            ))
    except SourceError as problem:
        result.update(problem=str(problem), billed=portal.costs_money and not isinstance(problem, Refused))
        logger.warning("Refresh: %s", problem)
    except Exception as problem:  # noqa: BLE001 (the other sources go on)
        result["problem"] = f"{portal.name}: {type(problem).__name__}"
        logger.exception("Saving the jobs of %s failed", portal.name)
    return result


# ── What is kept ─────────────────────────────────────────────────────────────

def _that_fit(portal: Portal, jobs: list[JobCreate]) -> list[JobCreate]:
    if portal.is_board:
        return [job for job in jobs if is_in_india(job.location)]
    # Companies whose own list we read are complete there, with better texts.
    return [job for job in jobs if _short(job.company) not in _OWN_BOARDS]


def _is_wanted(title: str) -> bool:
    return not get_settings().INGEST_TECH_ONLY or classify_role(title) != OTHER


_IN_MANY_NAMES = frozenset(
    "private pvt limited ltd llp inc com corporation india development centre center web services".split()
)


def _short(company: str) -> str:
    """"Amazon Development Centre (India) Private Limited" and "Amazon.com" are both Amazon."""
    return " ".join(word for word in re.findall(r"\w+", company.lower()) if word not in _IN_MANY_NAMES)


_OWN_BOARDS = {_short(portal.name) for portal in PORTALS.values() if portal.is_board}


# ── Saving ───────────────────────────────────────────────────────────────────

_LONG_AGO = datetime.min.replace(tzinfo=timezone.utc)
_AT_A_TIME = 100  # rows per statement


def save_jobs(
    db: Session, source: str, jobs: list[JobCreate], now: datetime, complete: bool = False, most: int = MOST_AT_ONCE
) -> dict[str, int]:
    """Add new jobs and bring known ones up to date, all or none.

    ``complete``: the source has no other jobs, so those that are missing here are gone.
    """
    wanted = [job for job in jobs if _is_wanted(job.title)]
    # The id as last key: the same posting must win every day, or alerts would repeat it.
    wanted.sort(key=lambda job: (job.posted_date or _LONG_AGO, job.source_id), reverse=True)

    rows: dict[str, dict] = {}
    places: dict[str, list[str]] = {}
    looks: set[tuple] = set()
    for job in wanted[:most]:
        description = clip(strip_html(job.description))
        facts, its_places = read_facts(job.title, job.company, description, job.location, job.work_model, job.job_type)
        row = {
            "source": source, "description": description, "last_seen_at": now, "is_active": True,
            **job.model_dump(exclude={"description", "work_model", "job_type"}), **facts,
        }
        # Some companies post the same opening several times.
        if _look(row) not in looks:
            looks.add(_look(row))
            rows[job.source_id] = row
            places[job.source_id] = its_places

    known = _ids(db, source, rows)
    _upsert(db, list(rows.values()))
    ids = _ids(db, source, rows)
    _set_places(db, {ids[source_id]: names for source_id, names in places.items()})

    not_here = [Job.source == source, Job.is_active, Job.last_seen_at < now]
    if complete and len(wanted) <= most:
        gone = db.execute(update(Job).where(*not_here).values(is_active=False)).rowcount
    else:
        older = db.execute(select(Job.id, *(getattr(Job, name) for name in _LOOK)).where(*not_here)).mappings()
        repeats = [job["id"] for job in older if _look(job) in looks]
        gone = len(repeats)
        if repeats:
            db.execute(update(Job).where(Job.id.in_(repeats)).values(is_active=False))
    db.commit()
    return {"found": len(rows), "inserted": len(rows) - len(known), "updated": len(known), "closed": gone}


_LOOK = ("company", "location", "text_key", "required_experience_years")


def _look(job) -> tuple:
    """Two jobs with the same one look the same to a visitor."""
    return tuple(value.lower() if isinstance(value, str) else value for value in (job[name] for name in _LOOK))


def _ids(db: Session, source: str, source_ids: Iterable[str]) -> dict[str, uuid.UUID]:
    rows = db.execute(select(Job.source_id, Job.id).where(Job.source == source, Job.source_id.in_(list(source_ids))))
    return dict(rows.tuples().all())


def _upsert(db: Session, rows: list[dict]) -> None:
    if not rows:
        return
    dialect = postgresql if db.bind.dialect.name == "postgresql" else sqlite
    statement = dialect.insert(Job)
    new = statement.excluded
    statement = statement.on_conflict_do_update(
        index_elements=[Job.source, Job.source_id],
        set_={
            **{name: new[name] for name in rows[0] if name not in ("source", "source_id")},
            # A source that leaves out the date today must not erase the one we know.
            "posted_date": func.coalesce(new.posted_date, Job.posted_date),
            "updated_at": func.now(),
        },
    )
    for i in range(0, len(rows), _AT_A_TIME):
        # Without the option, empty values would be left out, and the database would fill in its own.
        db.execute(statement, rows[i:i + _AT_A_TIME], execution_options={"render_nulls": True})


def _set_places(db: Session, places: dict[uuid.UUID, list[str]]) -> None:
    if places:
        db.execute(delete(JobPlace).where(JobPlace.job_id.in_(places)))
    if rows := [{"job_id": job_id, "place": place} for job_id, names in places.items() for place in names]:
        db.execute(insert(JobPlace), rows)


def _look_again(run_id: uuid.UUID, now: datetime) -> None:
    """The open jobs that no source has shown today: close the old ones, and read the
    others with today's rules, so that a better rule reaches all jobs."""
    with SessionLocal() as db:
        db.execute(update(Job).where(Job.is_active, Job.last_seen_at < now - _CLOSED_AFTER).values(is_active=False))
        db.commit()
        ids = db.scalars(select(Job.id).where(Job.is_active, Job.last_seen_at < now)).all()
        for i in range(0, len(ids), _AT_A_TIME):
            places = {}
            for job in db.scalars(select(Job).where(Job.id.in_(ids[i:i + _AT_A_TIME]))):
                portal = PORTALS.get(job.source)
                if not _is_wanted(job.title) or (portal and portal.is_board and not is_in_india(job.location)):
                    job.is_active = False
                    continue
                facts, places[job.id] = read_facts(
                    job.title, job.company, job.description, job.location, job.work_model, job.job_type
                )
                for name, value in facts.items():
                    setattr(job, name, value)
            _set_places(db, places)
            db.commit()
            _report(run_id)
