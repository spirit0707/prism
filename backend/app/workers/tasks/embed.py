import time

from app.models import Article, PipelineEvent
from app.services.embedder import embed_passage
from app.services.rubric_retrieval import ensure_rubric_embeddings
from app.workers.celery_app import celery_app
from app.workers.db import session_scope


@celery_app.task(name="app.workers.tasks.embed.refresh_rubric_embeddings")
def refresh_rubric_embeddings() -> dict:
    started = time.monotonic()
    with session_scope() as session:
        updated = ensure_rubric_embeddings(session)
        session.add(
            PipelineEvent(
                stage="refresh_rubric_embeddings",
                status="ok",
                error=f"updated={updated}" if updated else None,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )
    return {"updated": updated}


@celery_app.task(
    name="app.workers.tasks.embed.compute_embedding",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def compute_embedding(self, article_id: int) -> dict:
    started = time.monotonic()
    next_stage = False

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None or not article.content_clean:
            return {"article_id": article_id, "skipped": True}

        vec = embed_passage(article.content_clean)
        article.embedding = vec
        session.add(
            PipelineEvent(
                article_id=article_id,
                stage="embed",
                status="ok",
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )
        next_stage = True

    if next_stage:
        from app.workers.tasks.dedupe import dedupe_article
        dedupe_article.delay(article_id)

    return {"article_id": article_id}
