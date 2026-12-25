"""Accounts and guests: sign up, log in, log out, and who can see what."""
import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.security import hash_password, needs_rehash, verify_password
from app.domains.candidates.models import Candidate, Login
from app.domains.candidates.repository import CandidateRepository

PASSWORD = "correct horse battery"


@pytest.fixture
def signup(client):
    def send(email="ravi@example.com", name="Ravi", headers=None, password=PASSWORD):
        return client.post(
            "/api/auth/signup", json={"email": email, "full_name": name, "password": password}, headers=headers
        )
    return send


@pytest.fixture
def login(client):
    def send(email="ravi@example.com", password=PASSWORD):
        return client.post("/api/auth/login", json={"email": email, "password": password})
    return send


def bearer(reply) -> dict[str, str]:
    return {"Authorization": f"Bearer {reply.json()['access_token']}"}


# ── Passwords ────────────────────────────────────────────────────────────────

def test_password_hashes_are_salted_and_checked():
    first, second = hash_password("s3cret-pass"), hash_password("s3cret-pass")
    assert first != second
    assert first.startswith("$argon2id$")
    assert verify_password("s3cret-pass", first)
    assert not verify_password("wrong", first)
    assert not needs_rehash(first)


@pytest.mark.parametrize("stored", [None, "", "garbage", "scrypt$1$2", "scrypt$a$b$c$d$e", "$argon2id$broken"])
def test_unusable_hashes_never_match(stored):
    assert verify_password("x", stored) is False


def test_accounts_from_before_argon2_still_log_in_and_get_a_new_hash(client, db, signup, login):
    signup()
    key = hashlib.scrypt(PASSWORD.encode(), salt=b"0123456789abcdef", n=2**14, r=8, p=1, dklen=32)
    old = f"scrypt$16384$8$1${b'0123456789abcdef'.hex()}${key.hex()}"
    db.execute(update(Candidate).values(password_hash=old))
    db.commit()

    assert login(password="wrong password").status_code == 401
    assert login().status_code == 200
    assert db.scalar(select(Candidate.password_hash)).startswith("$argon2id$")
    assert login().status_code == 200


# ── Sign up and log in ───────────────────────────────────────────────────────

def test_signup_signs_in_and_never_returns_the_password(client, signup):
    reply = signup()
    assert reply.status_code == 201
    assert set(reply.json()) == {"id", "email", "full_name", "created_at", "access_token"}
    assert client.get("/api/candidates/me", headers=bearer(reply)).json()["email"] == "ravi@example.com"


@pytest.mark.parametrize("change", [{"password": "short"}, {"name": "   "}, {"name": "a\x00b"}, {"email": "nope"}])
def test_signup_refuses_bad_input(signup, change):
    assert signup(**change).status_code == 422


def test_email_spelling_does_not_matter(signup, login):
    assert signup(email=" Ravi@Example.com ").json()["email"] == "ravi@example.com"
    assert signup(email="RAVI@example.com").status_code == 409
    assert login(email="rAvI@example.com").status_code == 200


def test_two_signups_at_the_same_moment_give_one_account(client, signup, monkeypatch):
    signup()
    # The other request has not been saved yet when this one looks.
    monkeypatch.setattr(CandidateRepository, "get_account", lambda self, email: None)
    assert signup().status_code == 409


def test_unknown_email_and_wrong_password_get_the_same_answer(signup, login):
    signup()
    wrong, unknown = login(password="not my password"), login(email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_several_logins_work_side_by_side_and_end_one_by_one(client, signup, login):
    laptop, phone = bearer(signup()), bearer(login())
    assert client.post("/api/auth/logout", headers=phone).status_code == 204
    assert client.get("/api/candidates/me", headers=phone).status_code == 401
    assert client.get("/api/candidates/me", headers=laptop).status_code == 200


def test_logins_end_after_their_last_day(client, db, signup, login):
    old = bearer(signup())
    db.execute(update(Login).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    db.commit()
    assert client.get("/api/candidates/me", headers=old).status_code == 401
    login()
    assert len(db.scalars(select(Login)).all()) == 1  # the expired one is tidied up


def test_me_needs_a_login(client):
    assert client.get("/api/candidates/me").status_code == 401
    assert client.get("/api/candidates/me", headers={"Authorization": "Bearer made-up"}).status_code == 401


# ── Guests ───────────────────────────────────────────────────────────────────

def test_typing_a_guests_email_does_not_open_their_record(client, guest):
    owner = guest("priya@example.com", "Priya")
    stranger = guest("priya@example.com", "Mallory")
    mine, theirs = (client.get("/api/candidates/me", headers=h).json() for h in (owner, stranger))
    assert mine["full_name"] == "Priya"
    assert mine["id"] != theirs["id"]


def test_signing_up_with_a_guests_email_does_not_open_their_record(client, guest, signup):
    owner = guest("priya@example.com", "Priya")
    account = signup("priya@example.com", "Mallory").json()
    mine = client.get("/api/candidates/me", headers=owner).json()
    assert mine["full_name"] == "Priya"
    assert mine["id"] != account["id"]


def test_a_guest_keeps_their_record_when_they_sign_up_themselves(client, guest, signup, login):
    visit = guest("priya@example.com", "Priya")
    before = client.get("/api/candidates/me", headers=visit).json()["id"]
    assert signup("Priya@example.com", "Priya S", headers=visit).json()["id"] == before
    assert login("priya@example.com").json()["id"] == before


def test_signing_up_with_another_email_starts_fresh(client, guest, signup):
    visit = guest("priya@example.com")  # a shared computer: someone else signs up next
    before = client.get("/api/candidates/me", headers=visit).json()["id"]
    assert signup("ravi@example.com", headers=visit).json()["id"] != before


def test_guest_form_does_not_tell_who_has_an_account(client, guest, signup):
    account = signup()
    guest("ravi@example.com", "Mallory")  # same answer as for any other email
    assert client.get("/api/candidates/me", headers=bearer(account)).json()["full_name"] == "Ravi"


# ── Limits ───────────────────────────────────────────────────────────────────

def test_wrong_passwords_are_counted_per_email(client, signup, monkeypatch, limits_on):
    signup()
    signup("other@example.com")
    monkeypatch.setattr("app.core.ratelimit.login_limiter.limit", 1000)  # look at the email limit only
    for _ in range(10):
        assert client.post("/api/auth/login", json={"email": "ravi@example.com", "password": "guess"}).status_code == 401
    refused = client.post("/api/auth/login", json={"email": "RAVI@example.com", "password": PASSWORD})
    assert refused.status_code == 429
    assert "minutes" in refused.json()["detail"]
    assert client.post("/api/auth/login", json={"email": "other@example.com", "password": PASSWORD}).status_code == 200


def test_login_limit_ignores_made_up_addresses(client, limits_on):
    codes = [
        client.post(
            "/api/auth/login", json={"email": f"user{i}@example.com", "password": "guess"},
            headers={"X-Forwarded-For": f"198.51.100.{i}", "CF-Connecting-IP": f"198.51.100.{i}"},
        ).status_code
        for i in range(12)
    ]
    assert codes == [401] * 10 + [429] * 2
