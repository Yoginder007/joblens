import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import GUID


class Candidate(Base):
    """A person: an account (with a password) or one guest visit (without)."""

    __tablename__ = "candidates"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    # Stored trimmed and in lower case.
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # When they clicked the link we sent to this address. Only then do alerts go there.
    email_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # The database deletes everything below together with the person.
    logins = relationship("Login", back_populates="candidate", cascade="all, delete-orphan", passive_deletes=True)
    resumes = relationship("Resume", back_populates="candidate", cascade="all, delete-orphan", passive_deletes=True)
    subscriptions = relationship(
        "Subscription", back_populates="candidate", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        # Anyone can type any email in the guest form, so an address is only
        # unique, and only proves anything, together with a password.
        Index(
            "uq_candidates_account_email", "email", unique=True,
            postgresql_where=text("password_hash IS NOT NULL"),
            sqlite_where=text("password_hash IS NOT NULL"),
        ),
    )


class Login(Base):
    """One signed-in browser. A person can have several."""

    __tablename__ = "logins"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    candidate = relationship("Candidate", back_populates="logins")
