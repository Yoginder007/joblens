"""
Security primitives.

Four boundaries:
  1. Admin / server-to-server calls, with the ``X-API-Key`` header.
  2. Login tokens, so each person only reaches their own data. A token is shown
     once, when it is made; the database keeps only its SHA-256 hash.
  3. Account passwords, hashed with Argon2id.
  4. Links in emails, which prove that somebody reads mail at an address.
"""
import hashlib
import hmac
import secrets
import threading
import time
import uuid
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Header, HTTPException, status

from app.core.config import get_settings


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ── Passwords ────────────────────────────────────────────────────────────────
# OWASP's settings for Argon2id. scrypt at the strength OWASP asks for needs about
# 25 times the CPU, far too much for a server with a tenth of a core.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# Each check takes 19 MB, so only two run at a time.
_hash_slots = threading.BoundedSemaphore(2)
# Checked when the email is unknown, so that answer takes as long as a wrong password.
_NOBODY = _hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    with _hash_slots:
        if stored and stored.startswith("scrypt$"):
            return _verify_scrypt(password, stored)
        try:
            return _hasher.verify(stored or _NOBODY, password)
        except (VerificationError, InvalidHashError):
            return False


def needs_rehash(stored: str) -> bool:
    """True for hashes made with older settings; renew them at the next login."""
    return stored.startswith("scrypt$") or _hasher.check_needs_rehash(stored)


def _verify_scrypt(password: str, stored: str) -> bool:
    """Accounts from before Argon2: ``scrypt$<n>$<r>$<p>$<salt_hex>$<key_hex>``."""
    try:
        _, n, r, p, salt, key = stored.split("$")
        expected = bytes.fromhex(key)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=bytes.fromhex(salt),
            n=int(n), r=int(r), p=int(p), dklen=len(expected),
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


# ── Links in emails ──────────────────────────────────────────────────────────
# Signed, so nothing has to be stored. ``state`` is what the link is about (the
# address, the old password hash): once that has changed, older links are void.

def make_link_token(purpose: str, person_id: uuid.UUID, state: str, lifetime: timedelta) -> str:
    claim = f"{person_id.hex}.{int(time.time() + lifetime.total_seconds())}"
    return f"{claim}.{_sign_link(purpose, claim, state)}"


def link_token_person(token: str) -> uuid.UUID | None:
    """Who a token is for. Trust it only after ``check_link_token``."""
    try:
        return uuid.UUID(hex=token.split(".")[0])
    except ValueError:
        return None


def check_link_token(purpose: str, token: str, state: str) -> bool:
    claim, _, signature = token.rpartition(".")
    if not hmac.compare_digest(signature.encode(), _sign_link(purpose, claim, state).encode()):
        return False
    return int(claim.split(".")[1]) > time.time()


def _sign_link(purpose: str, claim: str, state: str) -> str:
    text = "\n".join(("email link", purpose, claim, state))
    return hmac.new(get_settings().SCRAPER_API_KEY.encode(), text.encode(), hashlib.sha256).hexdigest()


# ── Request headers ──────────────────────────────────────────────────────────

async def verify_api_key(x_api_key: str = Header(..., alias="X-API-Key")) -> None:
    """Check the admin key in constant time."""
    if not hmac.compare_digest(x_api_key.encode(), get_settings().SCRAPER_API_KEY.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")


def extract_bearer_token(authorization: str | None) -> str:
    """Pull the raw token out of an ``Authorization: Bearer <token>`` header."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")
    return authorization[7:].strip()
