import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Article
from app.models.article import ArticleStatus

SIMILARITY_DISTANCE_THRESHOLD = 0.08
DEDUP_WINDOW_DAYS = 7


def compute_text_hash(text: str) -> str:
    normalized = " ".join(text.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def find_duplicate(session: Session, article: Article) -> tuple[Article, str] | None:
    if article.text_hash:
        existing = session.execute(
            select(Article)
            .where(
                Article.text_hash == article.text_hash,
                Article.id != article.id,
                Article.status != ArticleStatus.DUPLICATE,
            )
            .limit(1)
        ).scalar_one_or_none()
        if existing:
            return existing, "hash"

    if article.embedding is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=DEDUP_WINDOW_DAYS)
        row = session.execute(
            select(
                Article,
                Article.embedding.cosine_distance(article.embedding).label("dist"),
            )
            .where(
                Article.id != article.id,
                Article.status != ArticleStatus.DUPLICATE,
                Article.embedding.is_not(None),
                Article.fetched_at >= cutoff,
            )
            .order_by("dist")
            .limit(1)
        ).first()
        if row is not None and row.dist is not None and row.dist < SIMILARITY_DISTANCE_THRESHOLD:
            return row.Article, f"cosine={1 - row.dist:.3f}"

    return None
