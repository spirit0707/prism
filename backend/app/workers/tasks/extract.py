import time

from app.models import Article, PipelineEvent
from app.models.article import ArticleStatus
from app.services.content_extractor import extract_article
from app.workers.celery_app import celery_app
from app.workers.db import session_scope


@celery_app.task(
    name="app.workers.tasks.extract.extract_content",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def extract_content(self, article_id: int) -> dict:
    started = time.monotonic()
    next_stage = False
    stage_status = "ok"
    error: str | None = None

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None:
            return {"article_id": article_id, "skipped": True}

        try:
            if (article.content_clean or "").strip():
                article.status = ArticleStatus.EXTRACTED
                stage_status = "skipped"
                next_stage = True
            elif not article.url:
                article.status = ArticleStatus.FAILED
                article.error_message = "No URL and no pre-extracted content"
                stage_status = "error"
                error = "no url"
            else:
                raw_html, clean_text = extract_article(article.url, fallback=article.content_raw)
                if clean_text:
                    article.content_raw = raw_html or article.content_raw
                    article.content_clean = clean_text
                    article.status = ArticleStatus.EXTRACTED
                    next_stage = True
                else:
                    article.status = ArticleStatus.FAILED
                    article.error_message = "No clean content could be extracted"
                    stage_status = "empty"
                    error = "no content"
        except Exception as e:
            article.status = ArticleStatus.FAILED
            article.error_message = str(e)[:500]
            stage_status = "error"
            error = str(e)[:500]
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="extract_content",
                    status=stage_status,
                    error=error,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
            raise

        session.add(
            PipelineEvent(
                article_id=article_id,
                stage="extract_content",
                status=stage_status,
                error=error,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )

    if next_stage:
        from app.workers.tasks.filter import filter_article

        filter_article.delay(article_id)

    return {"article_id": article_id, "status": stage_status}
