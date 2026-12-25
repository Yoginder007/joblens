"""Made-up open jobs, for the tests here and for those of the website."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.domains.jobs.models import Job, JobPlace
from app.services.embedding import embed_text, vector_key
from app.services.places import places_of


def make_jobs(db: Session, count: int = 1, text: str | None = None, **values) -> list[Job]:
    """Store open jobs; whatever isn't given gets a plain default.

    ``text``: what their vectors are made from. Without it they have none.
    """
    if text:
        values |= {"embedding": embed_text(text), "vector_key": vector_key(text)}
    jobs = [
        Job(**{
            "title": f"Backend Engineer {n}", "company": "Acme", "description": "Build things.",
            "technical_skills": ["Python"], "location": "Pune, India", "source": "Acme",
            "source_id": uuid.uuid4().hex, "job_url": f"https://jobs.example/{n}", "work_model": "remote",
            "role_category": "Backend", "scraped_at": datetime.now(timezone.utc) + timedelta(seconds=1),
            **values,
        })
        for n in range(count)
    ]
    db.add_all(jobs)
    db.flush()
    db.add_all(
        JobPlace(job_id=job.id, place=place) for job in jobs for place in places_of(job.location, job.work_model)
    )
    db.commit()
    return jobs
