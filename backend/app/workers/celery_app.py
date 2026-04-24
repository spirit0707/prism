from celery import Celery

from app.config import settings
from app.workers.beat_schedule import BEAT_SCHEDULE

celery_app = Celery(
    "prism",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.workers.tasks.fetch",
        "app.workers.tasks.extract",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule=BEAT_SCHEDULE,
)
