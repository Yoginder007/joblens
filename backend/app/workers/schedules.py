"""The timetable for ``celery beat``. On Render, which runs no beat process, GitHub Actions
does the same (.github/workflows/maintenance.yml)."""
from celery.schedules import crontab

BEAT_SCHEDULE = {
    # The free sources only. A search on LinkedIn or Indeed costs money, so nobody but
    # you starts it: POST /api/ingest {"tier": "paid"}
    "refresh-jobs": {
        "task": "refresh_jobs",
        "schedule": crontab(hour=3, minute=0),       # 03:00 UTC daily
    },
    # Weekly alerts too: each alert knows itself when it is due.
    "send-alerts": {
        "task": "send_alerts",
        "schedule": crontab(hour=8, minute=0),       # 08:00 UTC daily
    },
}
