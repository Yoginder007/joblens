import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.domains.candidates.models import Candidate
from app.domains.subscriptions.models import AlertDelivery, Subscription

# An alert is due again this long after its last run. That is a bit less than a day
# and a week, because the daily start can come hours too late or too early.
PAUSE = {"daily": timedelta(hours=12), "weekly": timedelta(days=6, hours=12)}


def _is_due(now: datetime):
    return and_(
        Subscription.is_active.is_(True),
        or_(
            Subscription.last_run_at.is_(None),
            *(
                and_(Subscription.frequency == frequency, Subscription.last_run_at < now - pause)
                for frequency, pause in PAUSE.items()
            ),
        ),
    )


class SubscriptionRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_active(self, candidate_id: uuid.UUID) -> list[Subscription]:
        return list(
            self.db.scalars(
                select(Subscription)
                .where(Subscription.candidate_id == candidate_id, Subscription.is_active.is_(True))
                .order_by(Subscription.created_at.desc(), Subscription.id)
            )
        )

    def list_due(self, now: datetime, with_email: bool) -> list[uuid.UUID]:
        """Alerts to run now. Emails only to addresses whose owner has confirmed them."""
        reachable = Subscription.channel == "webhook"
        if with_email:
            reachable = or_(reachable, Candidate.email_confirmed_at.is_not(None))
        return list(
            self.db.scalars(
                select(Subscription.id).join(Candidate).where(_is_due(now), reachable).order_by(Subscription.created_at)
            )
        )

    def claim(self, subscription_id: uuid.UUID, now: datetime) -> bool:
        """Mark an alert as running. Only one of several runs at the same time gets True."""
        claimed = self.db.execute(
            update(Subscription)
            .where(Subscription.id == subscription_id, _is_due(now))
            .values(last_run_at=now)
            .execution_options(synchronize_session=False)
        )
        self.db.commit()
        return claimed.rowcount == 1

    def set_last_run(self, subscription_id: uuid.UUID, moment: datetime | None) -> None:
        self.db.execute(
            update(Subscription)
            .where(Subscription.id == subscription_id)
            .values(last_run_at=moment)
            .execution_options(synchronize_session=False)
        )

    def sent_job_ids(self, subscription_id: uuid.UUID) -> set[uuid.UUID]:
        deliveries = self.db.scalars(
            select(AlertDelivery.job_ids).where(
                AlertDelivery.subscription_id == subscription_id, AlertDelivery.status == "sent"
            )
        )
        return {uuid.UUID(job_id) for job_ids in deliveries for job_id in job_ids or []}

    def stop_by_secret(self, secret: str) -> None:
        self.db.execute(
            update(Subscription)
            .where(Subscription.secret == secret, Subscription.channel == "email")
            .values(is_active=False)
            .execution_options(synchronize_session=False)
        )
