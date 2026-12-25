import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_token
from app.domains.candidates.models import Candidate, Login
from app.domains.resumes.models import Resume


class CandidateRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_account(self, email: str) -> Candidate | None:
        """The account with this email. Guests don't count: nobody checked theirs."""
        return self.db.scalar(
            select(Candidate).where(Candidate.email == email, Candidate.password_hash.is_not(None))
        )

    def get_by_token(self, token: str) -> Candidate | None:
        return self.db.scalar(
            select(Candidate).join(Login).where(
                Login.token_hash == hash_token(token), Login.expires_at > datetime.now(timezone.utc)
            )
        )

    def delete_login(self, token: str) -> None:
        self.db.execute(delete(Login).where(Login.token_hash == hash_token(token)))

    def delete_logins(self, candidate_id: uuid.UUID) -> None:
        self.db.execute(delete(Login).where(Login.candidate_id == candidate_id))

    def delete_expired_logins(self, candidate_id: uuid.UUID) -> None:
        self.db.execute(
            delete(Login).where(
                Login.candidate_id == candidate_id, Login.expires_at <= datetime.now(timezone.utc)
            )
        )

    def delete_old_visits(self, lifetime: timedelta) -> tuple[int, list[str]]:
        """Delete the guests who can't come back. Returns how many, and their files nobody has read.

        They came longer ago than ``lifetime``, and no login of theirs works any more. Those
        with a running alert stay.
        """
        now = datetime.now(timezone.utc)
        over = and_(
            Candidate.password_hash.is_(None),
            Candidate.created_at < now - lifetime,
            ~Candidate.logins.any(Login.expires_at > now),
            ~Candidate.subscriptions.any(is_active=True),
        )
        files = self.db.scalars(select(Resume.file_path).join(Candidate).where(over, Resume.file_path != "")).all()
        visits = self.db.execute(delete(Candidate).where(over).execution_options(synchronize_session=False))
        return visits.rowcount, list(files)
