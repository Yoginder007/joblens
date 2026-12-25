"""Job alerts from creating one to the email in the inbox, with a mail server of our own."""
import base64
import hashlib
import hmac
import json
import re
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, update

from app.core import ratelimit, security
from app.core.config import get_settings
from app.domains.candidates.models import Candidate
from app.domains.resumes.models import Resume
from app.domains.subscriptions import service
from app.domains.subscriptions.models import AlertDelivery, Subscription
from app.domains.subscriptions.repository import SubscriptionRepository
from app.domains.subscriptions.service import SubscriptionService
from app.services import webhook
from app.services.embedding import embed_text
from tests.mailserver import MailServer


@pytest.fixture
def inbox(monkeypatch):
    """Switches email on, with a server that keeps what it receives."""
    with MailServer() as server:
        for name, value in {
            "SMTP_HOST": "127.0.0.1", "SMTP_PORT": server.port, "SMTP_USE_TLS": False,
            "SMTP_FROM": "JobLens <alerts@joblens.example>", "SITE_URL": "https://site.example",
            "RENDER_EXTERNAL_URL": "https://api.example",
        }.items():
            monkeypatch.setattr(get_settings(), name, value)
        ratelimit.mails_per_address._hits.clear()
        yield server


@pytest.fixture
def alert(client, db, inbox, person):
    """A daily alert whose email address is confirmed."""
    me, resume_id = person
    assert client.post("/api/subscriptions", json={"resume_id": resume_id}, headers=me).status_code == 201
    db.execute(update(Candidate).values(email_confirmed_at=datetime.now(timezone.utc)))
    db.commit()
    inbox.received.clear()
    return db.scalar(select(Subscription))


@pytest.fixture
def next_day(db):
    """As if the last run was yesterday."""
    def go(days: float = 1):
        db.execute(update(Subscription).values(last_run_at=datetime.now(timezone.utc) - timedelta(days=days)))
        db.commit()
    return go


def _run(db) -> dict:
    return SubscriptionService(db).run_due()


def _text(message, kind: str = "plain") -> str:
    return message.get_body((kind,)).get_content().replace("\r\n", "\n")


def _titles(message) -> list[str]:
    return re.findall(r"Backend Engineer \d+", _text(message))


# ── Creating ─────────────────────────────────────────────────────────────────

def test_nothing_is_promised_without_a_mail_server(client, person):
    me, resume_id = person
    assert client.get("/api/health").json()["email_alerts"] is False
    reply = client.post("/api/subscriptions", json={"resume_id": resume_id}, headers=me)
    assert reply.status_code == 409
    assert "aren't available" in reply.json()["detail"]
    assert client.get("/api/subscriptions", headers=me).json() == []


def test_an_address_gets_alerts_only_after_its_owner_confirms(client, db, inbox, person, add_jobs):
    me, resume_id = person
    created = client.post("/api/subscriptions", json={"resume_id": resume_id}, headers=me).json()
    assert (created["destination"], created["confirmed"]) == ("asha@example.com", False)
    add_jobs()
    assert _run(db) == {"sent": 0, "failed": 0, "nothing_new": 0}

    [mail] = inbox.received
    assert mail["To"] == "asha@example.com"
    token = re.search(r"https://site\.example/email#confirm=(\S+)", _text(mail))[1]
    assert client.post("/api/auth/confirm-email", json={"token": token + "x"}).status_code == 422
    assert client.post("/api/auth/confirm-email", json={"token": token}).status_code == 204
    assert client.get("/api/subscriptions", headers=me).json()[0]["confirmed"] is True
    assert _run(db)["sent"] == 1


def test_a_confirmation_link_ends_and_belongs_to_one_address(client, db, inbox, person, monkeypatch):
    me, _ = person
    assert client.post("/api/auth/confirm-email/send", headers=me).status_code == 204
    token = re.search(r"#confirm=(\S+)", _text(inbox.received[0]))[1]
    with monkeypatch.context() as later:
        now = security.time.time
        later.setattr(security.time, "time", lambda: now() + 8 * 86400)
        assert client.post("/api/auth/confirm-email", json={"token": token}).status_code == 422
    db.execute(update(Candidate).values(email="someone@else.example"))
    db.commit()
    for bad in (token, "", "x", "a.b.c", f"{uuid.uuid4().hex}.99999999999.ff"):
        assert client.post("/api/auth/confirm-email", json={"token": bad}).status_code == 422, bad


def test_an_alert_that_cannot_be_confirmed_is_not_kept(client, inbox, person):
    me, resume_id = person
    inbox.refuse = True
    reply = client.post("/api/subscriptions", json={"resume_id": resume_id}, headers=me)
    assert reply.status_code == 503
    assert client.get("/api/subscriptions", headers=me).json() == []


def test_nobody_can_flood_an_inbox(client, inbox, person, limits_on):
    me, _ = person
    replies = [client.post("/api/auth/confirm-email/send", headers=me).status_code for _ in range(7)]
    assert replies == [204] * 5 + [429] * 2


@pytest.mark.parametrize("extra, field", [
    ({"filters": {"title_keyword": "python"}}, "title_keyword"),  # unknown names aren't dropped quietly
    ({"destination": "stranger@example.com"}, "own address"),
    ({"frequency": "instant"}, "frequency"),
    ({"channel": "webhook"}, "destination"),
])
def test_refuses_what_it_could_not_do(client, inbox, person, extra, field):
    me, resume_id = person
    reply = client.post("/api/subscriptions", json={"resume_id": resume_id, **extra}, headers=me)
    assert reply.status_code == 422
    assert field in reply.text


def test_the_same_alert_exists_once_and_there_is_a_limit(client, db, inbox, person):
    me, resume_id = person
    wish = {"resume_id": resume_id, "filters": {"roles": ["Backend"], "experience_max": 3}}
    assert client.post("/api/subscriptions", json=wish, headers=me).status_code == 201
    again = client.post("/api/subscriptions", json=wish, headers=me)
    assert (again.status_code, again.json()["detail"]) == (409, "You already have this alert.")

    # With a new résumé it stays one alert, too.
    newer = Resume(candidate_id=db.scalar(select(Candidate.id)), file_name="new.pdf", file_path="", status="ready")
    db.add(newer)
    db.commit()
    assert client.post("/api/subscriptions", json={**wish, "resume_id": str(newer.id)}, headers=me).status_code == 201
    [only] = client.get("/api/subscriptions", headers=me).json()
    assert only["resume_id"] == str(newer.id)

    ratelimit.mails_per_address._hits.clear()
    db.execute(update(Candidate).values(email_confirmed_at=datetime.now(timezone.utc)))
    db.commit()
    for n in range(service.MAX_ALERTS - 1):
        other = {"resume_id": resume_id, "filters": {"q": f"word{n}"}}
        assert client.post("/api/subscriptions", json=other, headers=me).status_code == 201
    assert client.post("/api/subscriptions", json={"resume_id": resume_id}, headers=me).status_code == 409


def test_other_people_cannot_see_or_stop_an_alert(client, alert, person, guest):
    stranger = guest("mallory@example.com")
    assert client.get("/api/subscriptions", headers=stranger).json() == []
    assert client.delete(f"/api/subscriptions/{alert.id}", headers=stranger).status_code == 404
    wish = {"resume_id": person[1]}
    assert client.post("/api/subscriptions", json=wish, headers=stranger).status_code == 404
    assert client.delete(f"/api/subscriptions/{alert.id}", headers=person[0]).status_code == 204
    assert client.get("/api/subscriptions", headers=person[0]).json() == []


# ── Sending ──────────────────────────────────────────────────────────────────

def test_the_email(db, inbox, alert, add_jobs):
    add_jobs(1, title="C++ <Engineer>", job_url="https://jobs.example/?a=1&b=2")
    add_jobs(1, title="No link", job_url="javascript:alert(1)")
    assert _run(db)["sent"] == 1
    [mail] = inbox.received
    assert mail["Subject"] == "2 new jobs for you"
    assert mail["From"] == "JobLens <alerts@joblens.example>"
    assert mail["Date"] and mail["Message-ID"].endswith("@joblens.example>")
    text, page = _text(mail), _text(mail, "html")
    assert "C++ <Engineer>\nAcme · Pune, India · " in text
    assert "https://jobs.example/?a=1&b=2" in text
    assert "C++ &lt;Engineer&gt;" in page and "https://jobs.example/?a=1&amp;b=2" in page
    assert "javascript:" not in text + page
    stop = f"stop={alert.secret}"
    assert stop in text and stop in page
    assert mail["List-Unsubscribe"] == f"<https://api.example/api/subscriptions/stop?token={alert.secret}>"
    assert mail["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"


def test_only_jobs_that_are_new_since_the_alert(db, inbox, alert, add_jobs):
    add_jobs(3, scraped_at=datetime.now(timezone.utc) - timedelta(days=2))  # already seen on the site
    assert _run(db) == {"sent": 0, "failed": 0, "nothing_new": 1}
    assert inbox.received == []


def test_every_job_arrives_exactly_once(db, inbox, alert, add_jobs, next_day):
    add_jobs(60)
    for _ in range(3):
        _run(db)
        next_day()
    assert [len(_titles(mail)) for mail in inbox.received] == [50, 10]
    assert len({title for mail in inbox.received for title in _titles(mail)}) == 60


def test_repeating_the_daily_call_sends_nothing_twice(client, inbox, alert, add_jobs, admin):
    add_jobs(2)
    first, second = (client.post("/api/maintenance/alerts", headers=admin).json() for _ in range(2))
    assert first == {"email": "on", "sent": 1, "failed": 0, "nothing_new": 0}
    assert second == {"email": "on", "sent": 0, "failed": 0, "nothing_new": 0}
    assert len(inbox.received) == 1


def test_two_runs_at_the_same_moment_send_one_email(db, alert):
    now = datetime.now(timezone.utc)
    repo = SubscriptionRepository(db)
    assert repo.list_due(now, with_email=True) == [alert.id]
    assert [repo.claim(alert.id, now) for _ in range(2)] == [True, False]


def test_what_could_not_be_sent_is_tried_again(db, inbox, alert, add_jobs):
    add_jobs(2)
    inbox.refuse = True
    assert _run(db) == {"sent": 0, "failed": 1, "nothing_new": 0}
    failed = db.scalar(select(AlertDelivery))
    assert failed.status == "failed" and "SMTP" in failed.error
    inbox.refuse = False
    assert _run(db)["sent"] == 1  # at the very next call, not a day later
    assert len(_titles(inbox.received[0])) == 2


def test_jobs_that_were_only_logged_do_not_count_as_sent(db, inbox, alert, add_jobs):
    """Until December 2026, alerts without a mail server were stored as delivered."""
    jobs = add_jobs(1)
    db.add(AlertDelivery(subscription_id=alert.id, channel="email", status="logged", job_ids=[str(jobs[0].id)]))
    db.commit()
    assert _run(db)["sent"] == 1


def test_weekly_alerts_wait_a_week(db, inbox, alert, add_jobs, next_day):
    alert.frequency = "weekly"
    db.commit()
    add_jobs()
    next_day(5)
    assert _run(db)["sent"] == 0
    next_day(6.9)  # the daily start isn't on the minute
    assert _run(db)["sent"] == 1


def test_all_filters_and_the_minimum_score_apply(client, db, inbox, person, add_jobs):
    me, resume_id = person
    filters = {
        "q": "engineer", "location": ["Pune, India", "Goa"], "work_model": "remote", "roles": ["Backend"],
        "sources": ["Acme"], "experience_max": 3, "posted_within_days": 7, "job_type": "full-time",
    }
    wish = {"resume_id": resume_id, "filters": filters, "min_score": 60}
    created = client.post("/api/subscriptions", json=wish, headers=me).json()
    assert {name: created["filters"][name] for name in filters} == filters
    db.execute(update(Candidate).values(email_confirmed_at=datetime.now(timezone.utc)))
    db.commit()

    old = datetime.now(timezone.utc) - timedelta(days=30)
    fits = {"job_type": "full-time", "required_experience_years": 2}
    for title, change in enumerate([
        {}, {"location": "Delhi, India"}, {"work_model": "on-site"}, {"role_category": "Data"},
        {"source": "Other"}, {"required_experience_years": 4}, {"posted_date": old}, {"job_type": "contract"},
        {"technical_skills": ["COBOL", "Ada"]},
    ]):
        add_jobs(1, **{**fits, "title": f"Backend Engineer {title}", **change})
    assert _run(db)["sent"] == 1
    assert _titles(inbox.received[-1]) == ["Backend Engineer 0"]


def test_best_match_first(db, inbox, alert, add_jobs):
    vector = embed_text("something else")
    add_jobs(1, title="Backend Engineer 1", technical_skills=["COBOL"], embedding=vector)
    add_jobs(1, title="Backend Engineer 2", technical_skills=["Python", "Django"], embedding=vector)
    add_jobs(1, title="Backend Engineer 3", technical_skills=["Python", "COBOL"], embedding=vector)
    _run(db)
    assert _titles(inbox.received[0]) == ["Backend Engineer 2", "Backend Engineer 3", "Backend Engineer 1"]


def test_stopping_from_the_email(client, db, inbox, alert, add_jobs):
    link = f"/api/subscriptions/stop?token={alert.secret}"
    opened = client.get(link, follow_redirects=False)  # mail scanners open every link
    assert opened.headers["location"] == f"https://site.example/email#stop={alert.secret}"
    assert client.post("/api/subscriptions/stop?token=wrong").status_code == 204
    add_jobs()
    assert _run(db)["sent"] == 1

    assert client.post(link, data={"List-Unsubscribe": "One-Click"}).status_code == 204
    add_jobs()
    db.execute(update(Subscription).values(last_run_at=None))
    db.commit()
    assert _run(db) == {"sent": 0, "failed": 0, "nothing_new": 0}


# ── Webhooks ─────────────────────────────────────────────────────────────────

@pytest.fixture
def receiver(monkeypatch):
    """Stands in for the internet: answers webhook calls and keeps them."""
    calls, answer = [], {"status": 200}

    def handle(request):
        calls.append(request)
        return httpx.Response(answer["status"])

    real = httpx.Client
    monkeypatch.setattr(webhook.httpx, "Client", lambda **kw: real(**kw, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(webhook.socket, "getaddrinfo", lambda *args: [(None, None, None, "", ("93.184.216.34", 443))])
    return calls, answer


def test_a_webhook_is_called_with_a_signature(client, db, person, add_jobs, receiver):
    calls, answer = receiver
    me, resume_id = person
    wish = {"resume_id": resume_id, "channel": "webhook", "destination": "https://hooks.example/jobs?x=1"}
    created = client.post("/api/subscriptions", json=wish, headers=me).json()
    assert created["confirmed"] is True
    assert "signing_secret" not in client.get("/api/subscriptions", headers=me).json()[0]
    add_jobs(1)

    answer["status"] = 500
    assert _run(db)["failed"] == 1
    answer["status"] = 302  # could lead anywhere, so it isn't followed
    assert _run(db)["failed"] == 1
    answer["status"] = 204
    assert _run(db)["sent"] == 1

    call = calls[-1]
    assert (call.url.host, call.headers["host"]) == ("93.184.216.34", "hooks.example")  # the address that was checked
    assert call.extensions["sni_hostname"] == "hooks.example"  # and the certificate of the name
    assert json.loads(call.content)["matches"][0]["title"] == "Backend Engineer 0"
    # As a receiver would check it (standardwebhooks.com).
    key = base64.b64decode(created["signing_secret"].removeprefix("whsec_"))
    signed = f"{call.headers['webhook-id']}.{call.headers['webhook-timestamp']}.".encode() + call.content
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    assert call.headers["webhook-signature"] == f"v1,{expected}"


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
])
def test_webhooks_cannot_reach_our_own_network(client, person, monkeypatch, ip):
    # One public address among them must not help either.
    found = [(None, None, None, "", (address, 443)) for address in ("93.184.216.34", ip)]
    monkeypatch.setattr(webhook.socket, "getaddrinfo", lambda *args: found)
    me, resume_id = person
    wish = {"resume_id": resume_id, "channel": "webhook", "destination": "https://hooks.example/"}
    reply = client.post("/api/subscriptions", json=wish, headers=me)
    assert reply.status_code == 422
    assert "public internet" in reply.json()["detail"]


@pytest.mark.parametrize("url", ["http://hooks.example/", "ftp://hooks.example/", "hooks.example", "https://", "https://["])
def test_webhook_addresses_must_be_https(client, person, url):
    me, resume_id = person
    wish = {"resume_id": resume_id, "channel": "webhook", "destination": url}
    reply = client.post("/api/subscriptions", json=wish, headers=me)
    assert reply.status_code == 422
    assert "webhook address" in reply.json()["detail"]
