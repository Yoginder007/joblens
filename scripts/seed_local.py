"""Fill the local SQLite database with real jobs, through the same code as the live refresh:

    cd backend
    python ../scripts/seed_local.py          free sources
    python ../scripts/seed_local.py --all    also LinkedIn and Indeed, which COST MONEY for each search

It needs the internet: every job comes from a live source, so each has a working link.
"""
import os
import sys

os.environ.setdefault("ENVIRONMENT", "local")
os.environ.setdefault("DATABASE_URL", "sqlite:///./jobmatch_local.db")
os.environ.setdefault("EMBEDDING_PROVIDER", "deterministic")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("UPLOAD_DIR", "./uploads")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import app.db.base  # noqa: E402,F401  (registers all models)
from app.core.database import SessionLocal, init_db  # noqa: E402
from app.domains.ingestion import service  # noqa: E402
from app.domains.ingestion.portals import portals_by_tier  # noqa: E402


def main() -> None:
    tier = "all" if "--all" in sys.argv else "free"
    init_db()
    with SessionLocal() as db:
        run, too_early = service.begin(db, portals_by_tier(tier), tier)
        if too_early:
            print(f"Left out, because they were searched less than a week ago: {', '.join(too_early)}")
        if run is None:
            return
        print(f"Reading {len(run.companies)} sources …")
        service.refresh(run.id)
        db.refresh(run)
        for result in sorted(run.results, key=lambda result: result["source"].lower()):
            print(f"  {result['source']:18} {result['found']:4} jobs  {result['problem'] or ''}")
        print(f"The refresh is {run.state}.")


if __name__ == "__main__":
    main()
