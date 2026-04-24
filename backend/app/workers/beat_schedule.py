from celery.schedules import crontab

from app.config import settings

BEAT_SCHEDULE = {
    "fetch-all-sources": {
        "task": "app.workers.tasks.fetch.fetch_all_sources",
        "schedule": crontab(minute=f"*/{settings.fetch_interval_minutes}"),
    },
}
