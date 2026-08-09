from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Article
from app.models.article import EMBEDDING_DIM, ArticleStatus
from app.services.assistant import RetrievedDoc, generate_answer
from app.services.embedder import embed_query

router = APIRouter(prefix="/assistant", tags=["assistant"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    top_k: int = Field(5, ge=1, le=10)
    min_similarity: float = Field(0.35, ge=0.0, le=1.0)
    rubric_id: int | None = None
    reviewed_only: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None


class SourceOut(BaseModel):
    n: int
    article_id: int
    title: str
    url: str | None
    source_id: int
    published_at: datetime | None
    similarity: float
    used: bool


class AskResponse(BaseModel):
    answer: str
    has_answer: bool
    sources: list[SourceOut]


def _pgvector_literal(vec: list[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in vec) + "]"


@router.post("/ask", response_model=AskResponse)
async def ask(
    payload: AskRequest,
    session: AsyncSession = Depends(get_session),
) -> AskResponse:
    vec = await run_in_threadpool(embed_query, payload.question)
    qv = _pgvector_literal(vec)

    filters = ["embedding IS NOT NULL", "status = :st_labeled"]
    params: dict = {
        "qv": qv,
        "st_labeled": ArticleStatus.LABELED,
        "knn_limit": min(4000, max(200, payload.top_k * 50)),
        "k": payload.top_k,
    }
    if payload.rubric_id is not None:
        filters.append(
            "id IN (SELECT article_id FROM article_rubrics WHERE rubric_id = :rubric_id)"
        )
        params["rubric_id"] = payload.rubric_id
    if payload.reviewed_only:
        filters.append("reviewed_by_human = true")
    if payload.date_from is not None:
        filters.append("published_at >= :date_from")
        params["date_from"] = payload.date_from
    if payload.date_to is not None:
        filters.append("published_at <= :date_to")
        params["date_to"] = payload.date_to

    where_sql = " AND ".join(filters)
    knn_sql = text(
        f"""
        WITH knn AS (
            SELECT id, (embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))) AS dist
            FROM articles
            WHERE {where_sql}
            ORDER BY embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))
            LIMIT :knn_limit
        )
        SELECT id, dist FROM knn ORDER BY dist LIMIT :k
        """
    )
    rank_result = await session.execute(knn_sql, params)
    pairs = [(int(r[0]), float(r[1])) for r in rank_result.all()]
    pairs = [(aid, 1.0 - dist) for aid, dist in pairs if (1.0 - dist) >= payload.min_similarity]

    if not pairs:
        return AskResponse(
            answer="В собранных данных нет информации по этому запросу.",
            has_answer=False,
            sources=[],
        )

    ids = [aid for aid, _ in pairs]
    rows = (await session.execute(select(Article).where(Article.id.in_(ids)))).scalars().all()
    by_id = {a.id: a for a in rows}

    docs: list[RetrievedDoc] = []
    meta: list[tuple[Article, float]] = []
    for n, (aid, sim) in enumerate(pairs, start=1):
        article = by_id.get(aid)
        if article is None or not article.content_clean:
            continue
        docs.append(
            RetrievedDoc(
                n=n,
                article_id=article.id,
                title=article.title,
                content_clean=article.content_clean,
                similarity=sim,
                published_at=article.published_at,
            )
        )
        meta.append((article, sim))

    if not docs:
        return AskResponse(
            answer="В собранных данных нет информации по этому запросу.",
            has_answer=False,
            sources=[],
        )

    result = await run_in_threadpool(generate_answer, payload.question, docs)
    used = set(result.get("sources_used") or [])

    sources = [
        SourceOut(
            n=doc.n,
            article_id=doc.article_id,
            title=article.title,
            url=article.url,
            source_id=article.source_id,
            published_at=article.published_at,
            similarity=sim,
            used=doc.n in used,
        )
        for doc, (article, sim) in zip(docs, meta)
    ]

    return AskResponse(
        answer=str(result.get("answer") or ""),
        has_answer=bool(result.get("has_answer", True)),
        sources=sources,
    )
