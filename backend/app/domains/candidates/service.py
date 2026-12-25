from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthError, ConflictError
from app.core.ratelimit import failed_logins
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.domains.candidates.models import Candidate, Login
from app.domains.candidates.repository import CandidateRepository
from app.domains.candidates.schemas import CandidateCreate, LoginRequest, SignupRequest

LOGIN_LIFETIME = timedelta(days=30)


class CandidateService:
    """Every method that signs someone in returns the person and their login token."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = CandidateRepository(db)

    def register_guest(self, payload: CandidateCreate) -> tuple[Candidate, str]:
        """Start a guest visit.

        It always gets a record of its own, even when the email is known already.
        The email isn't checked, so it must never open what someone else saved.
        """
        guest = Candidate(email=payload.email, full_name=payload.full_name)
        self.db.add(guest)
        return self._sign_in(guest)

    def signup(self, payload: SignupRequest, visitor: Candidate | None = None) -> tuple[Candidate, str]:
        """Create an account.

        ``visitor`` is whoever this browser is signed in as. If that is a guest
        with the same email, their record becomes the account and keeps its
        résumé and alerts.
        """
        if self.repo.get_account(payload.email):
            raise ConflictError("An account with this email already exists. Please log in.")

        own_guest_record = visitor and not visitor.password_hash and visitor.email == payload.email
        account = visitor if own_guest_record else Candidate(email=payload.email)
        account.full_name = payload.full_name
        account.password_hash = hash_password(payload.password)
        self.db.add(account)
        try:
            return self._sign_in(account)
        except IntegrityError:  # the same sign-up arrived twice at once
            self.db.rollback()
            raise ConflictError("An account with this email already exists. Please log in.") from None

    def login(self, payload: LoginRequest) -> tuple[Candidate, str]:
        failed_logins.check(payload.email)
        account = self.repo.get_account(payload.email)
        if not verify_password(payload.password, account.password_hash if account else None):
            failed_logins.hit(payload.email)
            raise AuthError("Invalid email or password")
        if needs_rehash(account.password_hash):
            account.password_hash = hash_password(payload.password)
        return self._sign_in(account)

    def logout(self, token: str) -> None:
        self.repo.delete_login(token)
        self.db.commit()

    def _sign_in(self, candidate: Candidate) -> tuple[Candidate, str]:
        token = generate_token()
        self.db.flush()
        self.repo.delete_expired_logins(candidate.id)
        self.db.add(Login(
            candidate_id=candidate.id, token_hash=hash_token(token),
            expires_at=datetime.now(timezone.utc) + LOGIN_LIFETIME,
        ))
        self.db.commit()
        return candidate, token
