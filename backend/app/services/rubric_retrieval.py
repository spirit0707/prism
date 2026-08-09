import hashlib
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Article, Rubric
from app.services.embedder import embed_passage, embed_query

logger = logging.getLogger(__name__)

TOP_K = 7

SIMILARITY_FLOOR = 0.30

_QUERY_TEXT_CHARS = 500


def _rubric_text_for_embedding(rubric: Rubric) -> str:
    if rubric.description:
        return f"{rubric.name}. {rubric.description}"
    return rubric.name


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure_rubric_embeddings(session: Session) -> int:
    rows = session.execute(select(Rubric)).scalars().all()
    updated = 0
    for rubric in rows:
        text = _rubric_text_for_embedding(rubric)
        text_hash = _hash_text(text)
        if rubric.embedding is not None and rubric.embedding_text_hash == text_hash:
            continue
        rubric.embedding = embed_passage(text)
        rubric.embedding_text_hash = text_hash
        updated += 1
        logger.info(
            "rubric_retrieval: re-embedded rubric id=%s name=%r", rubric.id, rubric.name
        )
    if updated:
        session.flush()
    return updated


def _article_query_text(article: Article) -> str:
    title = article.title or ""
    body = (article.content_clean or "")[:_QUERY_TEXT_CHARS]
    return f"{title}. {body}".strip(". ").strip()


def _fallback_enabled_rubrics(
    session: Session, top_k: int
) -> list[tuple[Rubric, float]]:
    rubrics = session.execute(
        select(Rubric).where(Rubric.enabled.is_(True)).order_by(Rubric.sort_order, Rubric.id)
    ).scalars().all()
    return [(r, 0.0) for r in rubrics[:top_k]]


def select_candidate_rubrics(
    session: Session,
    article: Article,
    top_k: int = TOP_K,
    similarity_floor: float = SIMILARITY_FLOOR,
) -> list[tuple[Rubric, float]]:
    query_text = _article_query_text(article)
    if not query_text:
        return _fallback_enabled_rubrics(session, top_k)

    if article.embedding is not None:
        query_vec = article.embedding
    else:
        query_vec = embed_query(query_text)

    rows = session.execute(
        select(
            Rubric,
            Rubric.embedding.cosine_distance(query_vec).label("dist"),
        )
        .where(
            Rubric.enabled.is_(True),
            Rubric.embedding.is_not(None),
        )
        .order_by("dist")
        .limit(top_k)
    ).all()

    candidates: list[tuple[Rubric, float]] = []
    for row in rows:
        if row.dist is None:
            continue
        similarity = 1.0 - float(row.dist)
        if similarity < similarity_floor:
            continue
        candidates.append((row.Rubric, similarity))

    if candidates:
        return candidates
    return _fallback_enabled_rubrics(session, top_k)
