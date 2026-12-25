import secrets
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import GUID, JSONType


def _new_secret() -> str:
    return secrets.token_hex(32)


class Subscription(Base):
    """A job alert: sends a person new jobs that fit their résumé and filters."""

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("candidates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
    )

    # The ``JobFilters`` that differ from their defaults.
    filters: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    min_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    frequency: Mapped[str] = mapped_column(String(10), default="daily")  # daily | weekly
    channel: Mapped[str] = mapped_column(String(10), default="email")  # email | webhook
    # The webhook's address. Emails always go to the person's own address.
    destination: Mapped[str | None] = mapped_column(String(512))
    # 64 hex digits. Whoever has them can stop the alert (link in each email);
    # for a webhook they are the key that signs the calls.
    secret: Mapped[str] = mapped_column(String(64), nullable=False, default=_new_secret)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set when a run starts, and put back when sending failed.
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    candidate = relationship("Candidate", back_populates="subscriptions")
    resume = relationship("Resume", back_populates="subscriptions")
    deliveries = relationship(
        "AlertDelivery", back_populates="subscription", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("idx_subscription_active_freq", "is_active", "frequency"),
    )


class AlertDelivery(Base):
    """One email or webhook call that was sent, or that failed."""

    __tablename__ = "alert_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # The jobs in it, as text ids. Those in a "sent" one are never sent again.
    job_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    match_count: Mapped[int] = mapped_column(Integer, default=0)
    channel: Mapped[str] = mapped_column(String(10))
    # sent | failed. Older rows may say "logged" or "skipped": nobody received those.
    status: Mapped[str] = mapped_column(String(10), default="sent")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription", back_populates="deliveries")
