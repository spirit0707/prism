from celery import Celery
from celery.signals import worker_process_init

from app.config import settings
from app.workers.beat_schedule import BEAT_SCHEDULE


@worker_process_init.connect
def _init_worker_db_after_fork(**_kwargs: object) -> None:
    from app.workers import db as worker_db

    worker_db.sync_engine.dispose()


celery_app = Celery(
    "prism",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.workers.tasks.fetch",
        "app.workers.tasks.extract",
        "app.workers.tasks.filter",
        "app.workers.tasks.embed",
        "app.workers.tasks.dedupe",
        "app.workers.tasks.label",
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
    task_default_queue="default",
    task_routes={
        "app.workers.tasks.label.label_article": {"queue": "llm"},
    },
)
