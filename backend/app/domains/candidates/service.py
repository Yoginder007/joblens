import html
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthError, ConflictError, UnavailableError, ValidationError
from app.core.ratelimit import failed_logins, mails_per_address
from app.core.security import (
    check_link_token,
    generate_token,
    hash_password,
    hash_token,
    link_token_person,
    make_link_token,
    needs_rehash,
    verify_password,
)
from app.domains.candidates.models import Candidate, Login
from app.domains.candidates.repository import CandidateRepository
from app.domains.candidates.schemas import CandidateCreate, LoginRequest, SignupRequest
from app.services.email import button, send_email

logger = logging.getLogger(__name__)

LOGIN_LIFETIME = timedelta(days=30)
CONFIRM_WITHIN = timedelta(days=7)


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

    # ── Confirming the email address ─────────────────────────────────────────
    def send_confirmation(self, person: Candidate) -> None:
        """Email a link that proves this address belongs to the person."""
        token = make_link_token("confirm", person.id, person.email, CONFIRM_WITHIN)
        link = f"{get_settings().site_url}/email#confirm={token}"
        intro = "Please confirm that this is your email address. After that, your job alerts can reach you."
        outro = f"The link works for {CONFIRM_WITHIN.days} days. If you didn't ask for this, just ignore this email."
        self._send(
            person.email, "Confirm your email for JobLens",
            text=f"{intro}\n\n{link}\n\n{outro}",
            body=f"<p>{html.escape(intro)}</p>{button('Confirm my email', link)}"
                 f'<p style="color:#666;font-size:12px;">{html.escape(outro)}</p>',
        )

    def confirm_email(self, token: str) -> None:
        person_id = link_token_person(token)
        person = person_id and self.db.get(Candidate, person_id)
        if not person or not check_link_token("confirm", token, person.email):
            raise ValidationError("This link has expired. Please ask for a new one.")
        if person.email_confirmed_at is None:
            person.email_confirmed_at = datetime.now(timezone.utc)
            self.db.commit()

    def _send(self, address: str, subject: str, text: str, body: str) -> None:
        if not get_settings().email_enabled:
            raise ConflictError("This server can't send emails yet.")
        mails_per_address.hit(address)
        self.db.commit()  # frees the connection while the mail server answers
        try:
            send_email(address, subject, text, body)
        except (OSError, ValueError) as problem:  # smtplib's errors are OSErrors
            logger.warning("Email couldn't be sent: %s", problem)
            raise UnavailableError("We couldn't send an email to your address. Please try again later.") from None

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
