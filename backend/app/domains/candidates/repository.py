import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_token
from app.domains.candidates.models import Candidate, Login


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
