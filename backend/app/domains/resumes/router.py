import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.exceptions import ValidationError
from app.core.ratelimit import status_limiter, stream_limiter, upload_limiter
from app.domains.candidates.dependencies import CurrentCandidate
from app.domains.resumes.models import Resume
from app.domains.resumes.schemas import ResumeCorrection, ResumeDetailResponse, ResumeUploadResponse
from app.domains.resumes.service import FINAL_STATUSES, ResumeService

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])

_STREAM_SECONDS = 180
_UPLOAD_DOCS = {
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}},
    }}}}
}


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(upload_limiter)],
    max_body_size=get_settings().max_file_bytes + 64 * 1024,  # the form around the file
    openapi_extra=_UPLOAD_DOCS,
)
async def upload_resume(request: Request, candidate: CurrentCandidate, db: Session = Depends(get_db)):
    """Upload a résumé as a PDF. It is read in the background: follow its status.

    The form is read here and not by FastAPI, which would take in the whole file
    before it checks the login.
    """
    candidate_id = candidate.id
    await run_in_threadpool(db.commit)  # a slow upload must not hold a database connection
    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ValidationError("Please choose a PDF file.")
        return await run_in_threadpool(ResumeService(db).upload, candidate_id, file)


@router.get("", response_model=list[ResumeDetailResponse], dependencies=[Depends(status_limiter)])
def list_resumes(candidate: CurrentCandidate, db: Session = Depends(get_db)):
    """The signed-in person's résumés, newest first."""
    return ResumeService(db).list_owned(candidate.id)


@router.get("/{resume_id}", response_model=ResumeDetailResponse, dependencies=[Depends(status_limiter)])
def get_resume(resume_id: uuid.UUID, candidate: CurrentCandidate, db: Session = Depends(get_db)):
    return ResumeService(db).get_owned(resume_id, candidate.id)


@router.patch("/{resume_id}", response_model=ResumeDetailResponse, dependencies=[Depends(status_limiter)])
def correct_resume(
    resume_id: uuid.UUID, correction: ResumeCorrection, candidate: CurrentCandidate, db: Session = Depends(get_db)
):
    """Correct the years of experience that we read from a résumé."""
    return ResumeService(db).correct_years(resume_id, candidate.id, correction.total_years_experience)


@router.delete(
    "/{resume_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(status_limiter)]
)
def delete_resume(resume_id: uuid.UUID, candidate: CurrentCandidate, db: Session = Depends(get_db)):
    """Delete a résumé, what was read from it, and the alerts that use it."""
    ResumeService(db).delete(resume_id, candidate.id)


@router.get("/{resume_id}/stream", dependencies=[Depends(stream_limiter)])
async def stream_resume_status(
    resume_id: uuid.UUID, candidate: CurrentCandidate, db: Session = Depends(get_db)
):
    """Server-Sent Events with the résumé's status until it is ``ready`` or ``failed``.

    Async on purpose: a sync generator would occupy a thread for every person who
    waits. Here only the short database reads borrow one.
    """
    await run_in_threadpool(ResumeService(db).get_owned, resume_id, candidate.id)
    await run_in_threadpool(db.close)  # don't hold a connection while streaming

    def current_status() -> str:
        with SessionLocal() as session:
            return session.scalar(select(Resume.status).where(Resume.id == resume_id)) or "failed"

    async def events():
        last = None
        for _ in range(_STREAM_SECONDS):
            current = await run_in_threadpool(current_status)
            if current != last:
                yield f"data: {json.dumps({'status': current})}\n\n"
                last = current
            if current in FINAL_STATUSES:
                return
            await asyncio.sleep(1)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )
