"""The API for the website's own tests (frontend/e2e): made-up jobs in an empty SQLite
file, no keys, and a mail server that keeps what it receives.

    cd backend
    python -m tests.site_api
"""
import uuid
from datetime import datetime, timedelta, timezone

import uvicorn

from tests.conftest import api, get_settings, init_db, SessionLocal  # sets everything up, before the app is loaded
from tests.jobs import make_jobs
from tests.mailserver import MailServer, text_of

KINDS = [
    ("Backend Engineer", "Backend", ["Python", "Django", "PostgreSQL"]),
    ("Frontend Engineer", "Frontend", ["React", "TypeScript"]),
    ("Data Engineer", "Data", ["Python", "Spark", "SQL"]),
    ("DevOps Engineer", "DevOps / SRE", ["AWS", "Docker", "Kubernetes"]),
]
COMPANIES = ["Acme", "Globex", "Initech"]
PLACES = ["Bengaluru, India", "Pune, India", "Hyderabad, India", "Mumbai / Chennai"]
CLOSED = uuid.UUID(int=1)


def add_jobs() -> None:
    """48 open jobs, the newest first, and a closed one."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for n in range(48):
            title, role, skills = KINDS[n % len(KINDS)]
            company = COMPANIES[n % len(COMPANIES)]
            make_jobs(
                db, text=" ".join(skills), title=f"{title} {n + 1}", role_category=role, technical_skills=skills,
                company=company, source=company, location=PLACES[n % 7 % len(PLACES)],
                description=f"{company} looks for a {title}.\n\nYou know {', '.join(skills)}.",
                summary=f"{company} looks for a {title}.", required_experience_years=[None, 0, 2, 4, 7][n % 5],
                work_model=["remote", "hybrid", "onsite", None][n % 4], job_type=["full-time", None][n % 2],
                posted_date=now - timedelta(days=n),
            )
        make_jobs(db, id=CLOSED, title="Closed Engineer", is_active=False)


if __name__ == "__main__":
    init_db()
    add_jobs()
    with MailServer() as mail:
        for name, value in mail.settings.items():
            setattr(get_settings(), name, value)

        @api.get("/test/mails")
        def mails(to: str) -> list[str]:
            """The texts of the emails to this address, newest last."""
            return [text_of(message) for message in mail.received if message["To"] == to]

        uvicorn.run(api, host="127.0.0.1", port=8000, log_level="warning")
