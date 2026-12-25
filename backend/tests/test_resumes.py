"""Uploading a résumé, following it, and deleting it."""
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.domains.matching import vectors
from app.domains.resumes import service
from app.domains.resumes.models import Resume
from app.domains.subscriptions.models import Subscription
from tests.pdfs import make_pdf

JANE = make_pdf(["Jane Doe", "Senior Backend Engineer", "5 years of experience with Python and PostgreSQL"])


@pytest.fixture
def upload(client):
    def send(login, content=JANE, name="jane.pdf"):
        return client.post("/api/resumes/upload", files={"file": (name, content, "application/pdf")}, headers=login)
    return send


@pytest.fixture
def finished(client):
    """Wait until a résumé is read; returns its details."""
    def wait(login, resume_id):
        for _ in range(200):
            body = client.get(f"/api/resumes/{resume_id}", headers=login).json()
            if body["status"] in service.FINAL_STATUSES:
                return body
            time.sleep(0.05)
        raise AssertionError(f"still {body['status']}")
    return wait


def files_left() -> list[str]:
    folder = get_settings().UPLOAD_DIR
    return os.listdir(folder) if os.path.isdir(folder) else []


def test_upload_is_read_and_its_file_deleted(guest, upload, finished):
    me = guest()
    reply = upload(me)
    assert reply.status_code == 202
    assert reply.json()["status"] == "pending"
    body = finished(me, reply.json()["id"])
    assert body["status"] == "ready"
    assert body["parsed_data"]["total_years_experience"] == 5
    assert files_left() == []


@pytest.mark.parametrize(("content", "message"), [
    (b"just text", "isn't a PDF"),
    (b"", "isn't a PDF"),
    (JANE + b" " * (get_settings().max_file_bytes + 1 - len(JANE)), "larger than 10 MB"),
])
def test_upload_refuses_other_files(guest, upload, content, message):
    reply = upload(guest(), content)
    assert reply.status_code == 422
    assert message in reply.json()["detail"]
    assert files_left() == []


def test_upload_needs_a_file(client, guest):
    assert client.post("/api/resumes/upload", data={"file": "text"}, headers=guest()).status_code == 422
    assert client.post("/api/resumes/upload", headers=guest()).status_code == 422


def test_upload_checks_the_login_before_it_reads_the_file(client):
    sent = []

    def body():
        for part in range(50):
            sent.append(part)
            yield b"x" * 100_000

    reply = client.post(
        "/api/resumes/upload", content=body(),
        headers={"Authorization": "Bearer made-up", "Content-Type": "multipart/form-data; boundary=b"},
    )
    assert reply.status_code == 401


def test_upload_refuses_more_than_the_limit_however_it_is_sent(client, guest):
    def body():
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n%PDF-'
        for _ in range(12):
            yield b"x" * 1024 * 1024
        yield b"\r\n--b--\r\n"

    reply = client.post(
        "/api/resumes/upload", content=body(), headers={**guest(), "Content-Type": "multipart/form-data; boundary=b"}
    )
    assert reply.status_code == 413


def test_unreadable_file_fails_with_a_reason_for_the_person(guest, upload, finished):
    me = guest()
    body = finished(me, upload(me, make_pdf([])).json()["id"])
    assert body["status"] == "failed"
    assert "couldn't read any text" in body["error"]
    assert files_left() == []


def _broken(*args):
    raise RuntimeError("secret internals")


def test_unexpected_problem_fails_without_technical_details(guest, upload, finished, monkeypatch):
    monkeypatch.setattr(service, "parse_resume_text", _broken)
    me = guest()
    body = finished(me, upload(me).json()["id"])
    assert body["status"] == "failed"
    assert "secret" not in body["error"]
    assert files_left() == []


def test_a_resume_is_ready_even_when_its_vector_has_to_wait(guest, upload, finished, monkeypatch, db):
    """The skills alone still give good matches."""
    with monkeypatch.context() as patch:
        patch.setattr(service, "embed_text", _broken)
        me = guest()
        assert finished(me, upload(me).json()["id"])["status"] == "ready"
    assert db.scalar(select(Resume.vector_key)) is None
    vectors.repair()  # runs after the next refresh or server start
    db.expire_all()
    assert db.scalar(select(Resume.vector_key))


def test_nothing_is_left_behind_when_saving_fails(guest, upload, monkeypatch):
    def full(*args):
        raise OSError("disk full")

    me = guest()
    monkeypatch.setattr(service.shutil, "copyfileobj", full)
    assert upload(me).status_code == 500
    assert files_left() == []


def test_very_long_and_odd_file_names_are_fine(guest, upload):
    reply = upload(guest(), name="r" * 300 + ".pdf")
    assert reply.status_code == 202
    assert len(reply.json()["file_name"]) == 255


def test_same_file_again_is_not_read_twice(guest, upload, finished):
    me = guest()
    first = upload(me).json()["id"]
    finished(me, first)
    assert upload(me).json()["id"] == first
    assert upload(guest()).json()["id"] != first  # but never shared between people


def test_only_the_owner_sees_and_deletes_a_resume(client, guest, upload):
    owner, other = guest(), guest()
    path = f"/api/resumes/{upload(owner).json()['id']}"
    assert client.get(path, headers=other).status_code == 404
    assert client.get(f"{path}/stream", headers=other).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.get("/api/resumes", headers=other).json() == []
    assert len(client.get("/api/resumes", headers=owner).json()) == 1


def test_deleting_a_resume_also_ends_its_alerts(client, db, guest, upload, finished):
    me = guest()
    resume_id = upload(me).json()["id"]
    finished(me, resume_id)
    db.add(Subscription(candidate_id=db.scalar(select(Resume.candidate_id)), resume_id=uuid.UUID(resume_id)))
    db.commit()
    assert client.delete(f"/api/resumes/{resume_id}", headers=me).status_code == 204
    assert db.scalars(select(Resume)).all() == []
    assert db.scalars(select(Subscription)).all() == []


def test_a_resume_interrupted_by_a_restart_is_reported(client, db, guest, upload, monkeypatch):
    monkeypatch.setattr(service._workers, "submit", lambda *args: None)  # the server stopped here
    me = guest()
    path = f"/api/resumes/{upload(me).json()['id']}"
    assert client.get(path, headers=me).json()["status"] == "pending"
    db.execute(update(Resume).values(updated_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
    db.commit()
    body = client.get(path, headers=me).json()
    assert body["status"] == "failed"
    assert "upload it again" in body["error"]


def test_stream_follows_the_status_and_needs_the_login_header(client, guest, upload):
    me = guest()
    path = f"/api/resumes/{upload(me).json()['id']}/stream"
    token = me["Authorization"].removeprefix("Bearer ")
    assert client.get(f"{path}?token={token}").status_code == 401  # addresses end up in logs
    reply = client.get(path, headers=me)
    assert reply.headers["content-type"].startswith("text/event-stream")
    assert '"status": "ready"' in reply.text.strip().split("\n\n")[-1]
