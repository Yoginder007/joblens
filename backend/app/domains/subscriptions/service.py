"""
Job alerts: new jobs that fit a saved résumé and its filters, by email or webhook.

``run_due`` is called once a day. A job counts as sent only when the mail server or
the webhook has accepted it, so whatever fails is tried again at the next call.
"""
import html
import logging
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError, ValidationError
from app.domains.candidates.models import Candidate
from app.domains.candidates.service import CandidateService
from app.domains.jobs.filters import JobFilters
from app.domains.jobs.models import Job
from app.domains.matching.service import MatchingService, MatchResult
from app.domains.resumes.service import ResumeService
from app.domains.subscriptions.models import AlertDelivery, Subscription
from app.domains.subscriptions.repository import SubscriptionRepository
from app.domains.subscriptions.schemas import SubscriptionCreate, SubscriptionCreated, SubscriptionResponse
from app.services.email import send_email
from app.services.webhook import WebhookAddressError, check_address, post_signed

logger = logging.getLogger(__name__)

MAX_ALERTS = 10  # per person
MAX_JOBS = 50  # per email; the rest follows with the next one

Matches = list[tuple[Job, MatchResult]]


class SubscriptionService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = SubscriptionRepository(db)

    # ── The person's alerts ──────────────────────────────────────────────────
    def create(self, person: Candidate, wish: SubscriptionCreate) -> SubscriptionCreated:
        resume = ResumeService(self.db).get_owned(wish.resume_id, person.id)
        if resume.status != "ready":
            raise ConflictError("This résumé hasn't been read yet.")
        if wish.channel == "webhook":
            try:
                check_address(wish.destination)
            except WebhookAddressError as problem:
                raise ValidationError(f"We can't use this webhook address: {problem}.") from None
        elif not get_settings().email_enabled:
            raise ConflictError("Email alerts aren't available on this server yet.")

        # One at a time per person, or a double click would make the same alert twice.
        self.db.execute(select(Candidate.id).where(Candidate.id == person.id).with_for_update())
        alerts = self.repo.list_active(person.id)
        values = dict(
            filters=wish.filters.model_dump(exclude_defaults=True), min_score=wish.min_score,
            frequency=wish.frequency, channel=wish.channel, destination=wish.destination,
        )
        alert = next((a for a in alerts if all(getattr(a, name) == value for name, value in values.items())), None)
        if alert and alert.resume_id == resume.id:
            raise ConflictError("You already have this alert.")
        if alert:
            alert.resume_id = resume.id  # the same alert, now with the new résumé
        elif len(alerts) >= MAX_ALERTS:
            raise ConflictError(f"You can have up to {MAX_ALERTS} alerts. Please remove one first.")
        else:
            alert = Subscription(candidate_id=person.id, resume_id=resume.id, **values)
            self.db.add(alert)
        self.db.commit()

        if wish.channel == "email" and person.email_confirmed_at is None:
            try:
                CandidateService(self.db).send_confirmation(person)
            except AppError:
                self.stop(person, alert.id)  # nobody could ever confirm it
                raise
        shown = self._shown(person, alert).model_dump()
        secret = f"whsec_{alert.secret}" if alert.channel == "webhook" else None
        return SubscriptionCreated(**shown, signing_secret=secret)

    def list(self, person: Candidate) -> list[SubscriptionResponse]:
        return [self._shown(person, alert) for alert in self.repo.list_active(person.id)]

    def stop(self, person: Candidate, subscription_id: uuid.UUID) -> None:
        alert = self.db.get(Subscription, subscription_id)
        if alert is None or alert.candidate_id != person.id:
            raise NotFoundError("Alert not found")
        alert.is_active = False
        self.db.commit()

    def stop_by_secret(self, secret: str) -> None:
        """Stop an alert from the link in its emails, without a login."""
        self.repo.stop_by_secret(secret)
        self.db.commit()

    @staticmethod
    def _shown(person: Candidate, alert: Subscription) -> SubscriptionResponse:
        by_email = alert.channel == "email"
        return SubscriptionResponse(
            id=alert.id, resume_id=alert.resume_id, filters=alert.filters, min_score=alert.min_score,
            frequency=alert.frequency, channel=alert.channel,
            destination=person.email if by_email else alert.destination,
            confirmed=not by_email or person.email_confirmed_at is not None,
            last_run_at=alert.last_run_at, created_at=alert.created_at,
        )

    # ── Sending ──────────────────────────────────────────────────────────────
    def run_due(self) -> dict[str, int]:
        """Send all alerts that are due. Calling it twice sends nothing twice."""
        now = datetime.now(timezone.utc)
        outcomes = Counter(sent=0, failed=0, nothing_new=0)
        for alert_id in self.repo.list_due(now, with_email=get_settings().email_enabled):
            try:
                outcome = self._run(alert_id, now)
            except Exception:
                self.db.rollback()
                logger.exception("Alert %s failed", alert_id)
                outcome = "failed"
            if outcome:
                outcomes[outcome] += 1
        return dict(outcomes)

    def _run(self, alert_id: uuid.UUID, now: datetime) -> str | None:
        alert = self.db.get(Subscription, alert_id)
        if alert is None:
            return None  # its owner has just deleted it
        previous_run = alert.last_run_at
        if not self.repo.claim(alert_id, now):
            return None  # another run is sending it
        matches = self._new_matches(alert)
        if not matches:
            return "nothing_new"
        delivery = AlertDelivery(
            subscription_id=alert_id, channel=alert.channel,
            job_ids=[str(job.id) for job, _ in matches], match_count=len(matches),
        )
        send = self._prepare(alert, matches)
        self.db.commit()  # frees the connection while we wait for the other side
        try:
            send()
        except Exception as problem:  # noqa: BLE001 (stored, and tried again at the next call)
            logger.warning("Alert %s couldn't be sent: %s", alert_id, problem)
            delivery.status, delivery.error = "failed", f"{type(problem).__name__}: {problem}"[:500]
            self.repo.set_last_run(alert_id, previous_run)
        else:
            delivery.status = "sent"
        self.db.add(delivery)
        self.db.commit()
        return delivery.status

    def _new_matches(self, alert: Subscription) -> Matches:
        matching = MatchingService(self.db)
        ranking = matching.rank(
            alert.resume, JobFilters(**alert.filters), min_score=float(alert.min_score),
            since=alert.created_at, leave_out=self.repo.sent_job_ids(alert.id),
        )
        return matching.with_jobs(ranking[:MAX_JOBS])

    def _prepare(self, alert: Subscription, matches: Matches) -> Callable[[], None]:
        """The finished message, ready to be sent without the database."""
        if alert.channel == "webhook":
            return partial(post_signed, alert.destination, _webhook_payload(alert, matches), alert.secret)
        settings = get_settings()
        text, body = _email(alert, matches, stop_page=f"{settings.site_url}/email#stop={alert.secret}")
        count = len(matches)
        return partial(
            send_email, alert.candidate.email, f"{count} new job{'s' if count > 1 else ''} for you", text, body,
            # Lets mail programs show their own "Unsubscribe" button (RFC 8058).
            headers={
                "List-Unsubscribe": f"<{settings.api_url}/api/subscriptions/stop?token={alert.secret}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
            },
        )


def _webhook_payload(alert: Subscription, matches: Matches) -> dict:
    return {
        "subscription_id": str(alert.id),
        "matches": [
            {
                "job_id": str(job.id), "title": job.title, "company": job.company, "location": job.location,
                "job_url": job.job_url, "match_score": round(result.match_score, 1),
            }
            for job, result in matches
        ],
    }


def _email(alert: Subscription, matches: Matches, stop_page: str) -> tuple[str, str]:
    """The email as plain text and as HTML."""
    wanted = JobFilters(**alert.filters).describe() or "all jobs"
    footer = f"You get this email because you set up a {alert.frequency} job alert on JobLens ({wanted})."
    text, rows = [], []
    for job, result in matches:
        facts = " · ".join(part for part in (job.company, job.location, f"{result.match_score:.0f}% match") if part)
        link = job.job_url if (job.job_url or "").startswith(("https://", "http://")) else None
        text.append("\n".join(part for part in (job.title, facts, link) if part))
        title = html.escape(job.title)
        if link:
            title = f'<a href="{html.escape(link, quote=True)}" style="color:#111;">{title}</a>'
        rows.append(
            f'<li style="margin:0 0 16px;"><strong>{title}</strong><br>'
            f'<span style="color:#555;font-size:13px;">{html.escape(facts)}</span></li>'
        )
    body = (
        '<h1 style="margin:0 0 16px;font-size:18px;">New jobs that match your résumé</h1>'
        f'<ul style="margin:0;padding:0;list-style:none;">{"".join(rows)}</ul>'
        f'<p style="margin:24px 0 0;color:#666;font-size:12px;">{html.escape(footer)}<br>'
        f'<a href="{html.escape(stop_page, quote=True)}" style="color:#666;">Stop this alert</a></p>'
    )
    return "\n\n".join(["New jobs that match your résumé", *text, f"--\n{footer}\nStop this alert: {stop_page}"]), body
