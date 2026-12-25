import html
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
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
from app.domains.resumes.repository import ResumeRepository
from app.domains.resumes.service import delete_file
from app.services.email import button, send_email

logger = logging.getLogger(__name__)

LOGIN_LIFETIME = timedelta(days=30)
CONFIRM_WITHIN = timedelta(days=7)
RESET_WITHIN = timedelta(hours=1)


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

    def delete(self, person: Candidate) -> None:
        """Delete a person and all that is theirs: logins, résumés and alerts."""
        files = ResumeRepository(self.db).waiting_files(person.id)
        self.db.delete(person)  # the database deletes the rest with them
        self.db.commit()
        for path in files:
            delete_file(path)

    # ── Links in emails ──────────────────────────────────────────────────────
    def send_confirmation(self, person: Candidate) -> None:
        """Email a link that proves this address belongs to the person."""
        address = person.email
        token = make_link_token("confirm", person.id, address, CONFIRM_WITHIN)
        allow_email(address)
        self.db.commit()  # frees the connection while the mail server answers
        sent = _send_link(
            address, "Confirm your email for JobLens",
            "Please confirm that this is your email address. After that, your job alerts can reach you.",
            "Confirm my email", f"confirm={token}",
            f"The link works for {CONFIRM_WITHIN.days} days. If you didn't ask for this, just ignore this email.",
        )
        if not sent:
            raise UnavailableError("We couldn't send an email to your address. Please try again later.")

    def confirm_email(self, token: str) -> None:
        person = self._person_from_link("confirm", token, "email")
        if person.email_confirmed_at is None:
            person.email_confirmed_at = datetime.now(timezone.utc)
            self.db.commit()

    def reset_password(self, token: str, password: str) -> tuple[Candidate, str]:
        """Set a new password with the link from our email. It ends all other logins."""
        account = self._person_from_link("reset", token, "password_hash")
        account.password_hash = hash_password(password)
        self.repo.delete_logins(account.id)
        return self._sign_in(account)

    def _person_from_link(self, purpose: str, token: str, state: str) -> Candidate:
        """``state``: the field that must not have changed since the link was sent."""
        person_id = link_token_person(token)
        person = person_id and self.db.get(Candidate, person_id)
        if not person or not check_link_token(purpose, token, getattr(person, state) or ""):
            raise ValidationError("This link has expired. Please ask for a new one.")
        return person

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


def delete_old_visits() -> None:
    """Delete guest visits for good once they are over, with everything in them.

    Runs after each refresh and each start of the server.
    """
    try:
        with SessionLocal() as db:
            deleted, files = CandidateRepository(db).delete_old_visits(LOGIN_LIFETIME)
            db.commit()
        for path in files:
            delete_file(path)
        if deleted:
            logger.info("Deleted %s old guest visits", deleted)
    except Exception:  # noqa: BLE001 (tried again next time)
        logger.exception("Deleting old guest visits failed")


def allow_email(address: str) -> None:
    """Refuse when we can't send any, or have sent this address enough for now."""
    if not get_settings().email_enabled:
        raise ConflictError("This server can't send emails yet.")
    mails_per_address.hit(address)


def send_password_reset(email: str) -> None:
    """Email a link for a new password, if this address has an account.

    Runs after the request has been answered. So neither the answer nor the time
    it takes tells a stranger who has an account.
    """
    with SessionLocal() as db:
        account = CandidateRepository(db).get_account(email)
        if account is None:
            return
        token = make_link_token("reset", account.id, account.password_hash, RESET_WITHIN)
    _send_link(
        email, "Choose a new password for JobLens",
        "Somebody, hopefully you, wants to choose a new password for your JobLens account.",
        "Choose a new password", f"reset={token}",
        "The link works once, and for one hour. If it wasn't you, just ignore this email: your password stays the same.",
    )


def _send_link(address: str, subject: str, intro: str, label: str, link: str, outro: str) -> bool:
    """An email with one button. ``link``: what follows ``/email#`` in the address.

    A server never sees that part, so it can't end up in a log.
    """
    url = f"{get_settings().site_url}/email#{link}"
    body = (
        f"<p>{html.escape(intro)}</p>{button(label, url)}"
        f'<p style="color:#666;font-size:12px;">{html.escape(outro)}</p>'
    )
    try:
        send_email(address, subject, f"{intro}\n\n{url}\n\n{outro}", body)
    except (OSError, ValueError) as problem:  # smtplib's errors are OSErrors
        logger.warning("Email couldn't be sent: %s", problem)
        return False
    return True
