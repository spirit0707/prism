import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Article, PipelineEvent, Source
from app.models.article import ArticleStatus
from app.services.rss_fetcher import fetch_feed
from app.workers.celery_app import celery_app
from app.workers.db import session_scope


@celery_app.task(name="app.workers.tasks.fetch.fetch_all_sources")
def fetch_all_sources() -> dict:
    with session_scope() as session:
        source_ids = [
            sid for (sid,) in session.execute(
                select(Source.id).where(Source.enabled.is_(True))
            ).all()
        ]
    for sid in source_ids:
        fetch_rss.delay(sid)
    return {"dispatched": len(source_ids)}


@celery_app.task(
    name="app.workers.tasks.fetch.fetch_rss",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def fetch_rss(self, source_id: int) -> dict:
    started = time.monotonic()
    new_article_ids: list[int] = []

    with session_scope() as session:
        source = session.get(Source, source_id)
        if source is None or not source.enabled:
            return {"source_id": source_id, "skipped": True}

        try:
            entries, new_etag = fetch_feed(source.url, etag=source.etag)
        except Exception as e:
            source.last_error = str(e)[:500]
            session.add(
                PipelineEvent(
                    source_id=source_id, stage="fetch_rss",
                    status="error", error=str(e)[:500],
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
            raise

        existing_urls = {
            url for (url,) in session.execute(
                select(Article.url).where(Article.url.in_([e.url for e in entries]))
            ).all()
        } if entries else set()

        now = datetime.now(timezone.utc)
        for entry in entries:
            if entry.url in existing_urls:
                continue
            article = Article(
                source_id=source.id,
                url=entry.url,
                guid=entry.guid,
                title=entry.title,
                content_raw=entry.summary,
                published_at=entry.published_at,
                fetched_at=now,
                status=ArticleStatus.NEW,
            )
            session.add(article)
            session.flush()
            new_article_ids.append(article.id)

        source.last_fetched_at = now
        source.last_error = None
        if new_etag:
            source.etag = new_etag

        session.add(
            PipelineEvent(
                source_id=source_id, stage="fetch_rss",
                status="ok",
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )

    from app.workers.tasks.extract import extract_content
    for aid in new_article_ids:
        extract_content.delay(aid)

    return {"source_id": source_id, "new": len(new_article_ids)}
