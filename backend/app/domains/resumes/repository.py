import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.resumes.models import Resume


class ResumeRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_for_candidate(self, resume_id: uuid.UUID, candidate_id: uuid.UUID) -> Resume | None:
        return self.db.scalar(
            select(Resume).where(Resume.id == resume_id, Resume.candidate_id == candidate_id)
        )

    def list_for_candidate(self, candidate_id: uuid.UUID) -> list[Resume]:
        return list(self.db.scalars(
            select(Resume).where(Resume.candidate_id == candidate_id)
            .order_by(Resume.created_at.desc(), Resume.id)
        ))

    def find_ready(self, candidate_id: uuid.UUID, content_hash: str) -> Resume | None:
        """The same file, uploaded before by the same person."""
        return self.db.scalar(
            select(Resume).where(
                Resume.candidate_id == candidate_id,
                Resume.content_hash == content_hash,
                Resume.status == "ready",
            ).order_by(Resume.created_at.desc()).limit(1)
        )

    def waiting_files(self, candidate_id: uuid.UUID) -> list[str]:
        """Uploads of this person that haven't been read, and deleted, yet."""
        return list(self.db.scalars(
            select(Resume.file_path).where(Resume.candidate_id == candidate_id, Resume.file_path != "")
        ))
