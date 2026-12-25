import hashlib
import logging
import os
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.domains.resumes.models import Resume
from app.domains.resumes.repository import ResumeRepository
from app.services.embedding import RESUME, embed_text, resume_text, vector_key
from app.services.parsing import parse_resume_text
from app.services.pdf import UnreadablePdf, read_pdf

logger = logging.getLogger(__name__)

FINAL_STATUSES = ("ready", "failed")
# Reading a résumé takes well under this. A longer silence means the server
# restarted in the middle.
STUCK_AFTER = timedelta(minutes=5)
_TRY_AGAIN = "Something went wrong while reading your résumé. Please upload it again."

# Render has no worker process, so there résumés are read in this one, a few at a
# time. Most of that time is spent waiting for Gemini.
_workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="resume")


class ResumeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ResumeRepository(db)

    def upload(self, candidate_id: uuid.UUID, file: UploadFile) -> Resume:
        settings = get_settings()
        if (file.size or 0) > settings.max_file_bytes:
            raise ValidationError(f"This file is larger than {settings.MAX_FILE_SIZE_MB} MB.")
        if b"%PDF-" not in file.file.read(1024):
            raise ValidationError("This file isn't a PDF. Please upload your résumé as a PDF.")

        file.file.seek(0)
        content_hash = hashlib.file_digest(file.file, "sha256").hexdigest()
        known = self.repo.find_ready(candidate_id, content_hash)
        if known and known.parsed_data.get("parser") == settings.RESUME_PARSER:
            return known

        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        path = os.path.join(settings.UPLOAD_DIR, f"{uuid.uuid4()}.pdf")
        resume = Resume(
            candidate_id=candidate_id,
            file_name=(file.filename or "resume.pdf").replace("\x00", "")[:255],
            file_path=path,
            content_hash=content_hash,
            status="pending",
        )
        try:
            file.file.seek(0)
            with open(path, "wb") as out:
                shutil.copyfileobj(file.file, out)
            self.db.add(resume)
            self.db.commit()
        except Exception:
            _delete_file(path)
            raise
        self.db.refresh(resume)

        if settings.CELERY_TASK_ALWAYS_EAGER:
            _workers.submit(process, resume.id)
        else:
            from app.workers.tasks import process_resume

            process_resume.delay(str(resume.id))
        return resume

    def list_owned(self, candidate_id: uuid.UUID) -> list[Resume]:
        return self.repo.list_for_candidate(candidate_id)

    def get_owned(self, resume_id: uuid.UUID, candidate_id: uuid.UUID) -> Resume:
        resume = self.repo.get_for_candidate(resume_id, candidate_id)
        if resume is None:
            raise NotFoundError("Résumé not found")
        if resume.status not in FINAL_STATUSES and _age(resume.updated_at) > STUCK_AFTER:
            resume.status, resume.error = "failed", _TRY_AGAIN
            self.db.commit()
        return resume

    def correct_years(self, resume_id: uuid.UUID, candidate_id: uuid.UUID, years: float | None) -> Resume:
        """The person knows better than our reader. The years decide which jobs they see."""
        resume = self.get_owned(resume_id, candidate_id)
        if resume.status != "ready":
            raise ConflictError("This résumé hasn't been read yet.")
        resume.parsed_data = {**(resume.parsed_data or {}), "total_years_experience": years}
        self.db.commit()
        return resume

    def delete(self, resume_id: uuid.UUID, candidate_id: uuid.UUID) -> None:
        """Delete a résumé and, with it, the alerts that use it."""
        resume = self.get_owned(resume_id, candidate_id)
        path = resume.file_path
        self.db.delete(resume)
        self.db.commit()
        _delete_file(path)


def process(resume_id: uuid.UUID) -> None:
    """Read, understand and embed one résumé, then delete its file.

    Runs outside a request with its own session. Every step is saved at once, so
    no database connection is held during the slow parts.
    """
    with SessionLocal() as db:
        def save(**values) -> None:
            db.execute(update(Resume).where(Resume.id == resume_id).values(**values))
            db.commit()

        path = db.scalar(select(Resume.file_path).where(Resume.id == resume_id))
        db.commit()
        if not path:  # deleted by its owner, or read already
            return
        try:
            save(status="processing")
            profile = parse_resume_text(read_pdf(path))
            save(status="embedding", parsed_data=profile)
            save(status="ready", error=None, **_vector(profile))
        except UnreadablePdf as exc:
            save(status="failed", error=str(exc))
        except Exception:  # noqa: BLE001
            logger.exception("Reading résumé %s failed", resume_id)
            db.rollback()
            save(status="failed", error=_TRY_AGAIN)
        finally:
            _delete_file(path)
            save(file_path="")


def _vector(profile: dict) -> dict:
    """Without it the skills still give good matches, and vectors.py makes it up later."""
    text = resume_text(profile)
    try:
        return {"embedding": embed_text(text, RESUME), "vector_key": vector_key(text)}
    except Exception:  # noqa: BLE001
        logger.exception("No vector for a résumé yet")
        return {}


def _age(moment: datetime) -> timedelta:
    if moment.tzinfo is None:  # SQLite drops the time zone
        moment = moment.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - moment


def _delete_file(path: str) -> None:
    if path and os.path.exists(path):
        os.remove(path)
