"""Celery Beat schedule for the continuous-alerts + maintenance pipeline."""
from celery.schedules import crontab

BEAT_SCHEDULE = {
    # Weekly alerts too: each alert knows itself when it is due.
    "send-alerts": {
        "task": "send_alerts",
        "schedule": crontab(hour=8, minute=0),       # 08:00 UTC daily
    },
    "deactivate-stale-jobs": {
        "task": "deactivate_stale_jobs",
        "schedule": crontab(hour=3, minute=0),       # 03:00 UTC daily
        "args": (30,),
    },
}
