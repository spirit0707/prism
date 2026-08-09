import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from app.models import Article, CollectorConfig, PipelineEvent, Source
from app.models.article import ArticleStatus
from app.services.rss_fetcher import fetch_feed
from app.services.sources.base import FetchedDocument
from app.services.sources.bootstrap import bootstrap_adapters
from app.services.sources.registry import get_adapter
from app.workers.celery_app import celery_app
from app.workers.db import session_scope

bootstrap_adapters()

AUTO_FETCH_SKIP_TYPES = frozenset({"manual"})


@celery_app.task(name="app.workers.tasks.fetch.auto_fetch_tick")
def auto_fetch_tick() -> dict:
    now = datetime.now(timezone.utc)

    with session_scope() as session:
        try:
            cfg = session.get(CollectorConfig, 1)
        except (ProgrammingError, OperationalError):
            return {"enabled": False, "skipped": True, "reason": "collector_config_missing"}
        if cfg is None:
            cfg = CollectorConfig(id=1, enabled=False, interval_minutes=60)
            session.add(cfg)
            session.flush()

        if not cfg.enabled:
            return {"enabled": False, "skipped": True}

        interval = int(cfg.interval_minutes or 60)
        if interval < 1:
            interval = 1

        if cfg.last_run_at is not None:
            delta_s = (now - cfg.last_run_at).total_seconds()
            if delta_s < interval * 60:
                return {"enabled": True, "skipped": True, "next_in_s": int(interval * 60 - delta_s)}

        cfg.last_run_at = now
        max_entries = cfg.max_entries_per_source

    fetch_all_sources.delay(max_entries=max_entries)
    return {"enabled": True, "dispatched": True, "max_entries_per_source": max_entries}


@celery_app.task(name="app.workers.tasks.fetch.fetch_all_sources")
def fetch_all_sources(max_entries: int | None = None) -> dict:
    with session_scope() as session:
        source_ids = [
            sid
            for (sid,) in session.execute(
                select(Source.id).where(
                    Source.enabled.is_(True),
                    Source.type.not_in(AUTO_FETCH_SKIP_TYPES),
                )
            ).all()
        ]
    for sid in source_ids:
        fetch_source.delay(sid, max_entries=max_entries)
    return {"dispatched": len(source_ids)}


def _ingest_documents(
    session,
    source: Source,
    docs: list[FetchedDocument],
) -> tuple[list[int], list[int]]:
    need_extract: list[int] = []
    ready_filter: list[int] = []
    if not docs:
        return need_extract, ready_filter

    external_ids = [d.external_id for d in docs]
    existing = {
        ext: (aid, status)
        for ext, aid, status in session.execute(
            select(Article.external_id, Article.id, Article.status).where(
                Article.source_id == source.id,
                Article.external_id.in_(external_ids),
            )
        ).all()
    }

    now = datetime.now(timezone.utc)
    for doc in docs:
        if doc.external_id in existing:
            continue
        clean = (doc.content_clean or "").strip()
        has_clean = bool(clean)
        try:
            with session.begin_nested():
                article = Article(
                    source_id=source.id,
                    external_id=doc.external_id[:512],
                    url=doc.canonical_url,
                    guid=doc.external_id if doc.ingest_kind == "rss" else None,
                    title=doc.title,
                    content_raw=doc.content_raw,
                    content_clean=clean if has_clean else None,
                    published_at=doc.published_at,
                    fetched_at=now,
                    status=ArticleStatus.EXTRACTED if has_clean else ArticleStatus.NEW,
                    content_type=doc.metadata.get("content_type", "document"),
                    ingest_kind=doc.ingest_kind,
                )
                session.add(article)
                session.flush()
                if has_clean:
                    ready_filter.append(article.id)
                else:
                    need_extract.append(article.id)
        except IntegrityError:
            continue

    return need_extract, ready_filter


@celery_app.task(
    name="app.workers.tasks.fetch.fetch_source",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def fetch_source(self, source_id: int, max_entries: int | None = None) -> dict:
    started = time.monotonic()
    need_extract: list[int] = []
    ready_filter: list[int] = []
    stage = "fetch_source"

    with session_scope() as session:
        source = session.get(Source, source_id)
        if source is None or not source.enabled:
            return {"source_id": source_id, "skipped": True}
        if source.type == "manual":
            return {"source_id": source_id, "skipped": True, "reason": "manual_use_import"}

        stage = f"fetch_{source.type}"
        try:
            if source.type == "rss":
                adapter = get_adapter("rss")
                docs = adapter.fetch(source, max_items=max_entries)
                _, new_etag = fetch_feed(source.url or "", etag=source.etag)
                if new_etag:
                    source.etag = new_etag
            else:
                adapter = get_adapter(source.type)
                docs = adapter.fetch(source, max_items=max_entries)

            need_extract, ready_filter = _ingest_documents(session, source, docs)
            source.last_fetched_at = datetime.now(timezone.utc)
            source.last_error = None

            session.add(
                PipelineEvent(
                    source_id=source_id,
                    stage=stage,
                    status="ok",
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
        except Exception as e:
            source.last_error = str(e)[:500]
            session.add(
                PipelineEvent(
                    source_id=source_id,
                    stage=stage,
                    status="error",
                    error=str(e)[:500],
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
            raise

    from app.workers.tasks.extract import extract_content
    from app.workers.tasks.filter import filter_article

    for aid in need_extract:
        extract_content.delay(aid)
    for aid in ready_filter:
        filter_article.delay(aid)

    return {
        "source_id": source_id,
        "new_extract": len(need_extract),
        "new_ready": len(ready_filter),
    }


@celery_app.task(
    name="app.workers.tasks.fetch.fetch_rss",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def fetch_rss(self, source_id: int, max_entries: int | None = None) -> dict:
    return fetch_source(source_id, max_entries=max_entries)
