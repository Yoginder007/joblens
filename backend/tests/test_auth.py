"""Accounts and guests: sign up, log in, log out, new password, delete, and who can see what."""
import hashlib
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.core import security
from app.core.security import hash_password, needs_rehash, verify_password
from app.domains.candidates.models import Candidate, Login
from app.domains.candidates.repository import CandidateRepository
from app.domains.candidates.service import delete_old_visits
from app.domains.resumes.models import Resume
from app.domains.subscriptions.models import AlertDelivery, Subscription
from tests.mailserver import text_of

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


# ── Forgotten password ───────────────────────────────────────────────────────

@pytest.fixture
def forgot(client):
    def send(email="ravi@example.com"):
        return client.post("/api/auth/forgot-password", json={"email": email})
    return send


@pytest.fixture
def reset(client):
    def send(token, password="a brand new one"):
        return client.post("/api/auth/reset-password", json={"token": token, "password": password})
    return send


def _token(mail) -> str:
    return re.search(r"https://site\.example/email#reset=(\S+)", text_of(mail))[1]


def test_a_new_password_by_email(client, inbox, signup, login, forgot, reset):
    before = bearer(signup())
    assert forgot("Ravi@Example.com").status_code == 202
    [mail] = inbox.received
    assert mail["To"] == "ravi@example.com"
    assert _token(mail) in text_of(mail, "html")

    assert reset(_token(mail), "short").status_code == 422  # and the link still works
    now = reset(_token(mail))
    assert now.status_code == 200
    assert client.get("/api/candidates/me", headers=bearer(now)).json()["email"] == "ravi@example.com"
    assert client.get("/api/candidates/me", headers=before).status_code == 401  # whoever that was
    assert login().status_code == 401
    assert login(password="a brand new one").status_code == 200


def test_a_reset_link_works_once_and_for_an_hour(client, inbox, signup, login, forgot, reset, monkeypatch):
    signup()
    forgot()
    forgot()
    first, second = map(_token, inbox.received)
    with monkeypatch.context() as later:
        now = security.time.time
        later.setattr(security.time, "time", lambda: now() + 3601)
        assert reset(first).status_code == 422
    assert reset(first).status_code == 200
    for void in (first, second):
        assert reset(void, "yet another one").status_code == 422
    assert login(password="a brand new one").status_code == 200


def test_links_are_only_good_for_what_they_were_sent_for(client, inbox, signup, forgot, reset):
    me = bearer(signup())
    client.post("/api/auth/confirm-email/send", headers=me)
    forgot()
    confirm = re.search(r"#confirm=(\S+)", text_of(inbox.received[0]))[1]
    assert reset(confirm).status_code == 422
    assert client.post("/api/auth/confirm-email", json={"token": _token(inbox.received[1])}).status_code == 422


def test_forgot_password_does_not_tell_who_has_an_account(client, inbox, guest, signup, forgot, limits_on):
    signup()
    guest("visitor@example.com")
    for email in ("ravi@example.com", "visitor@example.com", "nobody@example.com"):
        reply = forgot(email)
        assert (reply.status_code, reply.content) == (202, b"null"), email
    assert [mail["To"] for mail in inbox.received] == ["ravi@example.com"]
    # The limit per address counts for unknown ones too, and a mail server that fails isn't mentioned.
    assert [forgot("nobody@example.com").status_code for _ in range(5)] == [202] * 4 + [429]
    inbox.refuse = True
    assert forgot().status_code == 202


def test_no_reset_without_a_mail_server(forgot, signup):
    signup()
    assert forgot().status_code == 409


# ── Deleting ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("account", [False, True])
def test_deleting_takes_everything_along(client, db, person, signup, login, tmp_path, account):
    me, resume_id = person
    if account:
        me = bearer(signup("asha@example.com", headers=me))
    signup("other@example.com")
    waiting = tmp_path / "waiting.pdf"
    waiting.write_bytes(b"%PDF-")
    owner = db.scalar(select(Resume.candidate_id))
    db.add(Resume(candidate_id=owner, file_name="next.pdf", file_path=str(waiting), status="pending"))
    alert = Subscription(
        candidate_id=owner, resume_id=db.scalar(select(Resume.id)), filters={}, min_score=0,
        frequency="daily", channel="email",
    )
    db.add(alert)
    db.flush()
    db.add(AlertDelivery(subscription_id=alert.id, channel="email", status="sent", job_ids=[]))
    db.commit()

    assert client.delete("/api/candidates/me").status_code == 401
    assert client.delete("/api/candidates/me", headers=me).status_code == 204
    assert client.get("/api/candidates/me", headers=me).status_code == 401
    assert login("asha@example.com").status_code == 401
    assert not waiting.exists()
    db.expire_all()
    left = {table: db.scalar(select(func.count()).select_from(table)) for table in (Resume, Subscription, AlertDelivery)}
    assert set(left.values()) == {0}
    assert db.scalars(select(Candidate.email)).all() == ["other@example.com"]
    assert db.scalar(select(func.count()).select_from(Login)) == 1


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


def test_a_guest_visit_is_deleted_when_nobody_can_open_it_any_more(db, tmp_path):
    now = datetime.now(timezone.utc)
    unread = tmp_path / "unread.pdf"
    unread.write_bytes(b"%PDF-")

    def came(name, days_ago, login=None, alert=None, file="", password_hash=None):
        """``login``: the days it still works. ``alert``: does it still run?"""
        person = Candidate(
            full_name=name, email="a@example.com", password_hash=password_hash, created_at=now - timedelta(days=days_ago)
        )
        resume = Resume(candidate=person, file_name="cv.pdf", file_path=file, status="ready")
        db.add_all([person, resume])
        if login is not None:
            db.add(Login(candidate=person, token_hash=name, expires_at=now + timedelta(days=login)))
        if alert is not None:
            db.add(Subscription(candidate=person, resume=resume, is_active=alert))

    came("over", 31, login=-1, file=str(unread))
    came("over, signed out", 31)
    came("over, alert stopped", 31, login=-1, alert=False)
    came("still open", 29, login=1)
    came("signed out, but not over", 29)
    came("from before December 2026", 200, login=5)  # those logins got 30 more days
    came("alert", 200, login=-1, alert=True)
    came("account", 200, password_hash="x")
    db.commit()

    delete_old_visits()
    left = {"still open", "signed out, but not over", "from before December 2026", "alert", "account"}
    assert set(db.scalars(select(Candidate.full_name))) == left
    assert set(db.scalars(select(Candidate.full_name).join(Resume))) == left
    assert db.scalar(select(func.count(Login.id))) == 3
    assert not unread.exists()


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
