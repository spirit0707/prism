import time

from app.models import Article, PipelineEvent
from app.models.article import ArticleStatus
from app.services.deduper import find_duplicate
from app.workers.celery_app import celery_app
from app.workers.db import session_scope


@celery_app.task(
    name="app.workers.tasks.dedupe.dedupe_article",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def dedupe_article(self, article_id: int) -> dict:
    started = time.monotonic()
    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None:
            return {"article_id": article_id, "skipped": True}

        dup = find_duplicate(session, article)
        if dup is not None:
            dup_article, reason = dup
            article.status = ArticleStatus.DUPLICATE
            article.error_message = f"Duplicate of #{dup_article.id} ({reason})"
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="dedupe",
                    status="duplicate",
                    latency_ms=int((time.monotonic() - started) * 1000),
                    error=reason,
                )
            )
            return {"article_id": article_id, "status": ArticleStatus.DUPLICATE}

        article.status = ArticleStatus.DEDUPED
        session.add(
            PipelineEvent(
                article_id=article_id,
                stage="dedupe",
                status="ok",
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )

    from app.workers.tasks.label import label_article
    label_article.delay(article_id)

    return {"article_id": article_id, "status": ArticleStatus.DEDUPED}
