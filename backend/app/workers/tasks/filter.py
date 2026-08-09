import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Article, KeywordList, PipelineEvent
from app.models.article import ArticleStatus
from app.models.keyword_list import KeywordKind
from app.services.deduper import compute_text_hash
from app.services.language_detector import detect_language
from app.workers.celery_app import celery_app
from app.workers.db import session_scope

ALLOWED_LANGUAGES = {"ru"}


@celery_app.task(
    name="app.workers.tasks.filter.filter_article",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def filter_article(self, article_id: int) -> dict:
    started = time.monotonic()
    next_stage = False

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None or not article.content_clean:
            return {"article_id": article_id, "skipped": True}

        lang = detect_language(article.content_clean)
        article.language = lang

        if lang not in ALLOWED_LANGUAGES:
            article.status = ArticleStatus.REJECTED_LANG
            _log(session, article_id, "rejected_lang", started, f"lang={lang}")
            return {"article_id": article_id, "status": ArticleStatus.REJECTED_LANG}

        stopword_hit, missing_required = _apply_keyword_filters(session, article.content_clean)
        if stopword_hit:
            article.status = ArticleStatus.REJECTED_FILTER
            article.error_message = f"Stopword: {stopword_hit}"
            _log(session, article_id, "rejected_filter", started, f"stopword={stopword_hit}")
            return {"article_id": article_id, "status": ArticleStatus.REJECTED_FILTER}
        if missing_required:
            article.status = ArticleStatus.REJECTED_FILTER
            article.error_message = "No required keyword matched"
            _log(session, article_id, "rejected_filter", started, "no_required_match")
            return {"article_id": article_id, "status": ArticleStatus.REJECTED_FILTER}

        article.text_hash = compute_text_hash(article.content_clean)
        article.status = ArticleStatus.FILTERED
        article.error_message = None
        _log(session, article_id, "ok", started)
        next_stage = True

    if next_stage:
        from app.workers.tasks.embed import compute_embedding
        compute_embedding.delay(article_id)

    return {"article_id": article_id, "status": ArticleStatus.FILTERED}


def _apply_keyword_filters(session: Session, text: str) -> tuple[str | None, bool]:
    text_lower = text.lower()
    lists = session.execute(
        select(KeywordList).where(KeywordList.enabled.is_(True))
    ).scalars().all()

    required_lists: list[KeywordList] = []
    for kl in lists:
        if kl.kind == KeywordKind.STOPWORD:
            for word in kl.words or []:
                if word and word.lower() in text_lower:
                    return word, False
        elif kl.kind == KeywordKind.REQUIRED:
            required_lists.append(kl)

    if required_lists:
        for kl in required_lists:
            if not any(w and w.lower() in text_lower for w in (kl.words or [])):
                return None, True

    return None, False


def _log(session: Session, article_id: int, status: str, started: float, error: str | None = None):
    session.add(
        PipelineEvent(
            article_id=article_id,
            stage="filter",
            status=status,
            latency_ms=int((time.monotonic() - started) * 1000),
            error=error,
        )
    )
