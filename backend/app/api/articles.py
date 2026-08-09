import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Article, ArticleRubric, ArticleRubricSource, Rubric
from app.models.article import EMBEDDING_DIM, ArticleStatus
from app.schemas.article import (
    ArticleDetail,
    ArticleListItem,
    ArticleRubricOut,
    ArticleSearchHit,
)
from app.services.embedder import embed_query
from app.services.entity_resolver import ALLOWED_ENTITY_TYPES, normalize_entity_type
from app.services.metrics import compute_ner_metrics, compute_rubric_metrics

router = APIRouter(prefix="/articles", tags=["articles"])

ALLOWED_EXPORT_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "url",
        "title",
        "published_at",
        "fetched_at",
        "language",
        "text",
        "rubric_id",
        "llm_confidence",
        "entities",
        "reviewed_by_human",
        "status",
        "source_id",
    }
)
DEFAULT_EXPORT_FIELDS: tuple[str, ...] = (
    "id",
    "url",
    "title",
    "published_at",
    "language",
    "text",
    "rubric_id",
    "llm_confidence",
    "entities",
    "reviewed_by_human",
)


def _dispatch_from_stage(article_id: int, stage: str) -> None:
    if stage == "extract":
        from app.workers.tasks.extract import extract_content

        extract_content.delay(article_id)
    elif stage == "filter":
        from app.workers.tasks.filter import filter_article

        filter_article.delay(article_id)
    elif stage == "embed":
        from app.workers.tasks.embed import compute_embedding

        compute_embedding.delay(article_id)
    elif stage == "dedupe":
        from app.workers.tasks.dedupe import dedupe_article

        dedupe_article.delay(article_id)
    elif stage == "label":
        from app.workers.tasks.label import label_article

        label_article.delay(article_id)


_REPROCESS_STATUS: dict[str, str] = {
    "extract": ArticleStatus.NEW,
    "filter": ArticleStatus.EXTRACTED,
    "embed": ArticleStatus.FILTERED,
    "dedupe": ArticleStatus.FILTERED,
    "label": "labeling",
}


async def _prepare_article_for_reprocess(
    session: AsyncSession,
    article: Article,
    stage: str,
) -> None:
    article.status = _REPROCESS_STATUS[stage]
    article.error_message = None
    if stage == "embed":
        article.embedding = None
    if stage == "filter":
        article.text_hash = None
        article.language = None
    if stage == "label":
        article.llm_rubric_id = None
        article.llm_confidence = None
        article.llm_entities = None
        await session.execute(
            delete(ArticleRubric).where(
                ArticleRubric.article_id == article.id,
                ArticleRubric.source.in_(
                    [ArticleRubricSource.LLM, ArticleRubricSource.RETRIEVAL_CANDIDATE]
                ),
            )
        )


def _reprocess_prerequisite_error(article: Article, stage: str) -> str | None:
    if stage == "extract":
        if article.url:
            return None
        if (article.content_clean or "").strip():
            return None
        return "no_url_or_content"
    if stage in {"filter", "embed", "dedupe", "label"}:
        if not (article.content_clean or "").strip():
            return "no_clean_content"
    return None


def _parse_export_fields(fields_param: str | None) -> tuple[str, ...]:
    if not fields_param or not fields_param.strip():
        return DEFAULT_EXPORT_FIELDS
    parts = [p.strip() for p in fields_param.split(",") if p.strip()]
    if not parts:
        return DEFAULT_EXPORT_FIELDS
    unknown = [p for p in parts if p not in ALLOWED_EXPORT_FIELDS]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown export fields: {', '.join(unknown)}. Allowed: {', '.join(sorted(ALLOWED_EXPORT_FIELDS))}",
        )
    return tuple(parts)


def _parse_rubric_ids(rubric_ids: str | None) -> list[int] | None:
    if not rubric_ids or not rubric_ids.strip():
        return None
    out: list[int] = []
    for part in rubric_ids.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part))
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid rubric_ids segment: {part!r}") from None
    return out or None


def _article_export_row(a: Article) -> dict:
    entities_container = (a.human_entities or a.llm_entities) or {}
    entities_list = entities_container.get("entities") if isinstance(entities_container, dict) else None
    if not isinstance(entities_list, list):
        entities_list = []

    normalized_entities: list[dict] = []
    for e in entities_list:
        if not isinstance(e, dict):
            continue
        t = normalize_entity_type(str(e.get("type", "")))
        text = str(e.get("text", "")).strip()
        if not text:
            continue
        normalized_entities.append({"text": text, "type": t})

    return {
        "id": a.id,
        "url": a.url,
        "title": a.title,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "fetched_at": a.fetched_at.isoformat() if a.fetched_at else None,
        "language": a.language,
        "text": a.content_clean or a.content_raw or "",
        "rubric_id": a.human_rubric_id or a.llm_rubric_id,
        "llm_confidence": a.llm_confidence,
        "entities": json.dumps(normalized_entities, ensure_ascii=False),
        "reviewed_by_human": a.reviewed_by_human,
        "status": a.status,
        "source_id": a.source_id,
    }


def _filter_row_keys(row: dict, fields: tuple[str, ...]) -> dict:
    return {k: row[k] for k in fields if k in row}


class EntityIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    type: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @field_validator("type")
    @classmethod
    def normalize_type(cls, value: str) -> str:
        v = normalize_entity_type(value)
        if v not in ALLOWED_ENTITY_TYPES:
            raise ValueError(f"Entity type must be one of: {', '.join(sorted(ALLOWED_ENTITY_TYPES))}")
        return v

    @field_validator("end")
    @classmethod
    def ensure_end_gt_start(cls, value: int, info) -> int:
        start = info.data.get("start")
        if start is not None and value <= start:
            raise ValueError("end must be greater than start")
        return value


class EntitiesPayload(BaseModel):
    entities: list[EntityIn] = Field(default_factory=list)


@router.get("", response_model=list[ArticleListItem])
async def list_articles(
    source_id: int | None = Query(None),
    status: str | None = Query(None),
    status_in: str | None = Query(
        None, description="Comma-separated list of statuses (OR-filter)"
    ),
    rubric_id: int | None = Query(
        None, description="Filter by labeled rubric (human override > LLM)"
    ),
    reviewed: bool | None = Query(
        None, description="True — только проверенные человеком, False — только непроверенные"
    ),
    sort: str = Query(
        "published_desc",
        pattern="^(published_desc|confidence_asc)$",
        description="published_desc — свежие сверху; confidence_asc — низкая LLM-уверенность сверху",
    ),
    limit: int = Query(50, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> list[Article]:
    query = select(Article)
    if sort == "confidence_asc":
        query = query.order_by(
            Article.llm_confidence.asc().nulls_last(),
            Article.id.asc(),
        )
    else:
        query = query.order_by(
            Article.published_at.desc().nulls_last(), Article.id.desc()
        )
    if source_id is not None:
        query = query.where(Article.source_id == source_id)
    if status:
        query = query.where(Article.status == status)
    if status_in:
        statuses = [s.strip() for s in status_in.split(",") if s.strip()]
        if statuses:
            query = query.where(Article.status.in_(statuses))
    if rubric_id is not None:
        query = query.where(
            ((Article.human_rubric_id == rubric_id))
            | (
                (Article.human_rubric_id.is_(None))
                & (Article.llm_rubric_id == rubric_id)
            )
        )
    if reviewed is not None:
        query = query.where(Article.reviewed_by_human.is_(reviewed))
    query = query.limit(limit).offset(offset)
    result = await session.execute(query)
    return list(result.scalars().all())


def _pgvector_literal(vec: list[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in vec) + "]"


@router.get("/search", response_model=list[ArticleSearchHit])
async def search_articles(
    q: str = Query(..., min_length=2, max_length=500),
    limit: int = Query(20, ge=1, le=100),
    min_similarity: float = Query(0.4, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_session),
) -> list[ArticleSearchHit]:
    vec = await run_in_threadpool(embed_query, q)
    qv = _pgvector_literal(vec)
    knn_limit = min(8000, max(400, limit * 50))
    fetch_limit = min(600, max(limit * 12, limit + 30))

    knn_sql = text(
        f"""
        WITH knn AS (
            SELECT id, (embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))) AS dist
            FROM articles
            WHERE embedding IS NOT NULL
            ORDER BY embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))
            LIMIT :knn_limit
        )
        SELECT a.id, knn.dist
        FROM articles a
        INNER JOIN knn ON knn.id = a.id
        WHERE a.status IN (
            :st_labeled,
            :st_deduped,
            :st_filtered,
            :st_extracted
        )
        ORDER BY knn.dist
        LIMIT :fetch_limit
        """
    )
    rank_result = await session.execute(
        knn_sql,
        {
            "qv": qv,
            "knn_limit": knn_limit,
            "fetch_limit": fetch_limit,
            "st_labeled": ArticleStatus.LABELED,
            "st_deduped": ArticleStatus.DEDUPED,
            "st_filtered": ArticleStatus.FILTERED,
            "st_extracted": ArticleStatus.EXTRACTED,
        },
    )
    pairs: list[tuple[int, float]] = [(int(r[0]), float(r[1])) for r in rank_result.all()]
    if not pairs:
        return []

    ids = [pid for pid, _ in pairs]
    rows_articles = (
        await session.execute(select(Article).where(Article.id.in_(ids)))
    ).scalars().all()
    by_id = {a.id: a for a in rows_articles}

    hits: list[ArticleSearchHit] = []
    for aid, dist in pairs:
        similarity = 1.0 - dist
        if similarity < min_similarity:
            continue
        article = by_id.get(aid)
        if article is None:
            continue
        base = ArticleListItem.model_validate(article)
        hits.append(ArticleSearchHit(**base.model_dump(), similarity=similarity))
        if len(hits) >= limit:
            break
    return hits


class ReviewPayload(BaseModel):
    action: str = Field(..., pattern="^(approve|reject)$")
    rubric_id: int | None = None
    entities: dict | None = None


@router.post("/{article_id}/review")
async def review_article(
    article_id: int,
    payload: ReviewPayload,
    session: AsyncSession = Depends(get_session),
) -> dict:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")

    if payload.action == "reject":
        article.status = ArticleStatus.REJECTED_HUMAN
        article.reviewed_by_human = True
        await session.commit()
        return {"article_id": article_id, "status": article.status}

    if payload.entities is not None:
        try:
            parsed_entities = EntitiesPayload.model_validate(payload.entities)
            entities_value: dict | None = {
                "entities": [entity.model_dump() for entity in parsed_entities.entities]
            }
        except ValidationError as e:
            raise HTTPException(status_code=422, detail=f"Invalid entities JSON: {str(e)}") from e
    else:
        entities_value = None

    article.human_rubric_id = payload.rubric_id
    article.human_entities = entities_value
    article.reviewed_by_human = True
    if article.status != ArticleStatus.LABELED:
        article.status = ArticleStatus.LABELED
    await session.commit()
    return {"article_id": article_id, "status": article.status}


@router.get("/stats")
async def articles_stats(
    session: AsyncSession = Depends(get_session),
) -> dict:
    by_status_result = await session.execute(
        select(Article.status, func.count(Article.id)).group_by(Article.status)
    )
    by_status = {status_value: int(count) for status_value, count in by_status_result.all()}
    total = sum(by_status.values())

    reviewed_result = await session.execute(
        select(func.count(Article.id)).where(Article.reviewed_by_human.is_(True))
    )
    reviewed_count = int(reviewed_result.scalar() or 0)

    unreviewed_labeled_result = await session.execute(
        select(func.count(Article.id))
        .where(Article.status == ArticleStatus.LABELED)
        .where(Article.reviewed_by_human.is_(False))
    )
    unreviewed_labeled_count = int(unreviewed_labeled_result.scalar() or 0)

    reviewed_labeled_result = await session.execute(
        select(func.count(Article.id))
        .where(Article.status == ArticleStatus.LABELED)
        .where(Article.reviewed_by_human.is_(True))
    )
    reviewed_labeled_count = int(reviewed_labeled_result.scalar() or 0)

    by_content_type_result = await session.execute(
        select(Article.content_type, func.count(Article.id)).group_by(Article.content_type)
    )
    by_content_type = {k: int(v) for k, v in by_content_type_result.all()}

    by_ingest_kind_result = await session.execute(
        select(Article.ingest_kind, func.count(Article.id)).group_by(Article.ingest_kind)
    )
    by_ingest_kind = {k: int(v) for k, v in by_ingest_kind_result.all()}

    return {
        "total": total,
        "by_status": by_status,
        "by_content_type": by_content_type,
        "by_ingest_kind": by_ingest_kind,
        "reviewed_count": reviewed_count,
        "reviewed_labeled_count": reviewed_labeled_count,
        "unreviewed_labeled_count": unreviewed_labeled_count,
    }


@router.get("/metrics")
async def articles_metrics(session: AsyncSession = Depends(get_session)) -> dict:
    rubric_rows = (await session.execute(
        select(Rubric.id, Rubric.name)
    )).all()
    rubric_names = {int(rid): name for rid, name in rubric_rows}

    pairs = (await session.execute(
        select(Article.llm_rubric_id, Article.human_rubric_id)
        .where(Article.reviewed_by_human.is_(True))
    )).all()
    rubric_metrics = compute_rubric_metrics(
        [(p, t) for p, t in pairs],
        rubric_names=rubric_names,
    )

    entities_pairs = (await session.execute(
        select(Article.llm_entities, Article.human_entities)
        .where(Article.reviewed_by_human.is_(True))
    )).all()
    ner_metrics = compute_ner_metrics([(p, t) for p, t in entities_pairs])

    return {
        "rubric": rubric_metrics.as_dict(),
        "ner": ner_metrics.as_dict(),
    }


@router.get("/export")
async def export_articles(
    reviewed_only: bool = Query(True, description="Только статьи с reviewed_by_human=true"),
    published_from: datetime | None = Query(None, description="Нижняя граница published_at (включительно)"),
    published_to: datetime | None = Query(None, description="Верхняя граница published_at (включительно)"),
    rubric_ids: str | None = Query(
        None,
        description="Список id рубрик через запятую (человек > LLM при фильтре)",
    ),
    fields: str | None = Query(
        None,
        description="Колонки через запятую; по умолчанию набор для датасета",
    ),
    fmt: str = Query("jsonl", pattern="^(jsonl|csv)$"),
    session: AsyncSession = Depends(get_session),
) -> Response:
    field_keys = _parse_export_fields(fields)
    rubric_filter = _parse_rubric_ids(rubric_ids)

    q = select(Article).order_by(Article.id.asc())
    if reviewed_only:
        q = q.where(Article.reviewed_by_human.is_(True))
    if published_from is not None:
        q = q.where(Article.published_at.is_not(None)).where(Article.published_at >= published_from)
    if published_to is not None:
        q = q.where(Article.published_at.is_not(None)).where(Article.published_at <= published_to)
    if rubric_filter is not None:
        q = q.where(
            or_(
                Article.human_rubric_id.in_(rubric_filter),
                and_(
                    Article.human_rubric_id.is_(None),
                    Article.llm_rubric_id.in_(rubric_filter),
                ),
            )
        )

    result = await session.execute(q)
    articles = list(result.scalars().all())

    rows: list[dict] = []
    for a in articles:
        full = _article_export_row(a)
        rows.append(_filter_row_keys(full, field_keys))

    if fmt == "csv":
        import csv
        import io

        buf = io.StringIO()
        buf.write("﻿")
        fieldnames = list(field_keys)
        writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=dataset.csv"},
        )

    jsonl = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else "")
    return Response(
        content=jsonl,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": "attachment; filename=dataset.jsonl"},
    )


@router.get("/{article_id}/similar", response_model=list[ArticleSearchHit])
async def list_similar_articles(
    article_id: int,
    limit: int = Query(12, ge=1, le=50),
    min_similarity: float = Query(0.35, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_session),
) -> list[ArticleSearchHit]:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    if article.embedding is None:
        return []

    raw_vec = article.embedding
    vec = list(raw_vec.tolist()) if hasattr(raw_vec, "tolist") else [float(x) for x in raw_vec]
    qv = _pgvector_literal(vec)

    knn_limit = min(8000, max(400, limit * 50))
    fetch_limit = min(600, max(limit * 12, limit + 30))

    knn_sql = text(
        f"""
        WITH knn AS (
            SELECT id, (embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))) AS dist
            FROM articles
            WHERE embedding IS NOT NULL AND id != :aid
            ORDER BY embedding <=> CAST(:qv AS vector({EMBEDDING_DIM}))
            LIMIT :knn_limit
        )
        SELECT a.id, knn.dist
        FROM articles a
        INNER JOIN knn ON knn.id = a.id
        ORDER BY knn.dist
        LIMIT :fetch_limit
        """
    )
    rank_result = await session.execute(
        knn_sql,
        {
            "qv": qv,
            "aid": article_id,
            "knn_limit": knn_limit,
            "fetch_limit": fetch_limit,
        },
    )
    pairs: list[tuple[int, float]] = [(int(r[0]), float(r[1])) for r in rank_result.all()]
    if not pairs:
        return []

    ids = [pid for pid, _ in pairs]
    rows_articles = (await session.execute(select(Article).where(Article.id.in_(ids)))).scalars().all()
    by_id = {a.id: a for a in rows_articles}

    hits: list[ArticleSearchHit] = []
    for aid, dist in pairs:
        similarity = 1.0 - dist
        if similarity < min_similarity:
            continue
        row = by_id.get(aid)
        if row is None:
            continue
        base = ArticleListItem.model_validate(row)
        hits.append(ArticleSearchHit(**base.model_dump(), similarity=similarity))
        if len(hits) >= limit:
            break
    return hits


class ReprocessFromStagePayload(BaseModel):
    from_stage: str = Field(
        ...,
        pattern="^(extract|filter|embed|dedupe|label)$",
        description="С какого Celery-этапа продолжить цепочку",
    )


@router.post("/{article_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_one_article(
    article_id: int,
    payload: ReprocessFromStagePayload,
    session: AsyncSession = Depends(get_session),
) -> dict:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    err = _reprocess_prerequisite_error(article, payload.from_stage)
    if err == "no_clean_content":
        raise HTTPException(
            status_code=400,
            detail="Для этого этапа нужен извлечённый текст (content_clean). Сначала «Извлечение».",
        )
    if err == "no_url":
        raise HTTPException(status_code=400, detail="У статьи нет URL для повторного извлечения.")
    await _prepare_article_for_reprocess(session, article, payload.from_stage)
    await session.commit()
    _dispatch_from_stage(article_id, payload.from_stage)
    return {
        "article_id": article_id,
        "from_stage": payload.from_stage,
        "dispatched": 1,
        "status": article.status,
    }


_RUBRIC_SOURCE_ORDER = {
    ArticleRubricSource.HUMAN: 0,
    ArticleRubricSource.LLM: 1,
    ArticleRubricSource.RETRIEVAL_CANDIDATE: 2,
}


async def _load_article_rubrics(
    session: AsyncSession, article_id: int
) -> list[ArticleRubricOut]:
    rows = (
        await session.execute(
            select(
                ArticleRubric.rubric_id,
                ArticleRubric.source,
                ArticleRubric.confidence,
                ArticleRubric.rank,
                Rubric.name,
                Rubric.color,
            )
            .join(Rubric, Rubric.id == ArticleRubric.rubric_id)
            .where(ArticleRubric.article_id == article_id)
        )
    ).all()
    items = [
        ArticleRubricOut(
            rubric_id=r.rubric_id,
            name=r.name,
            color=r.color,
            source=r.source,
            confidence=r.confidence,
            rank=r.rank,
        )
        for r in rows
    ]
    items.sort(
        key=lambda x: (
            _RUBRIC_SOURCE_ORDER.get(x.source, 99),
            -(x.confidence if x.confidence is not None else 0.0),
            x.rank if x.rank is not None else 9999,
        )
    )
    return items


@router.get("/{article_id}", response_model=ArticleDetail)
async def get_article(
    article_id: int, session: AsyncSession = Depends(get_session)
) -> ArticleDetail:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    rubrics = await _load_article_rubrics(session, article_id)
    base = ArticleDetail.model_validate(article)
    base.rubrics = rubrics
    return base


class BulkReviewPayload(BaseModel):
    ids: list[int] = Field(..., min_length=1)
    action: str = Field(..., pattern="^(approve|reject)$")
    rubric_id: int | None = None


@router.post("/review-bulk", status_code=status.HTTP_200_OK)
async def review_articles_bulk(
    payload: BulkReviewPayload,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await session.execute(select(Article).where(Article.id.in_(payload.ids)))
    articles = list(result.scalars().all())

    for article in articles:
        if payload.action == "reject":
            article.status = ArticleStatus.REJECTED_HUMAN
            article.reviewed_by_human = True
        else:
            article.human_rubric_id = payload.rubric_id
            article.reviewed_by_human = True
            if article.status != ArticleStatus.LABELED:
                article.status = ArticleStatus.LABELED

    await session.commit()
    return {"updated": len(articles)}


@router.delete("/{article_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_article(article_id: int, session: AsyncSession = Depends(get_session)) -> None:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    await session.delete(article)
    await session.commit()


@router.delete("", status_code=status.HTTP_200_OK)
async def delete_articles_bulk(
    confirm: bool = Query(False, description="Must be true to delete"),
    status_eq: str | None = Query(None, description="Delete only with this status"),
    status_in: str | None = Query(None, description="Comma-separated statuses for OR deletion"),
    source_id: int | None = Query(None, description="Delete only for this source"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    if not confirm:
        raise HTTPException(status_code=400, detail="Set confirm=true to delete")

    stmt = delete(Article)
    if status_eq:
        stmt = stmt.where(Article.status == status_eq)
    if status_in:
        statuses = [s.strip() for s in status_in.split(",") if s.strip()]
        if statuses:
            stmt = stmt.where(Article.status.in_(statuses))
    if source_id is not None:
        stmt = stmt.where(Article.source_id == source_id)

    result = await session.execute(stmt)
    await session.commit()
    return {"deleted": result.rowcount or 0}


class ReprocessBulkPayload(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=500)
    from_stage: str = Field(
        ...,
        pattern="^(extract|filter|embed|dedupe|label)$",
    )


@router.post("/reprocess-bulk", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_articles_bulk(
    payload: ReprocessBulkPayload,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await session.execute(select(Article).where(Article.id.in_(payload.ids)))
    by_id = {a.id: a for a in result.scalars().all()}
    dispatched = 0
    skipped: list[dict] = []
    for aid in payload.ids:
        article = by_id.get(aid)
        if article is None:
            skipped.append({"id": aid, "reason": "not_found"})
            continue
        err = _reprocess_prerequisite_error(article, payload.from_stage)
        if err == "no_clean_content":
            skipped.append({"id": aid, "reason": "no_clean_content"})
            continue
        if err == "no_url":
            skipped.append({"id": aid, "reason": "no_url"})
            continue
        await _prepare_article_for_reprocess(session, article, payload.from_stage)
        _dispatch_from_stage(aid, payload.from_stage)
        dispatched += 1
    await session.commit()
    return {
        "dispatched": dispatched,
        "from_stage": payload.from_stage,
        "skipped": skipped,
    }


class HumanRubricsPayload(BaseModel):

    rubric_ids: list[int] = Field(default_factory=list, max_length=10)


async def _replace_human_rubrics(
    session: AsyncSession, article: Article, rubric_ids: list[int]
) -> list[int]:
    seen: set[int] = set()
    ordered_ids = []
    for rid in rubric_ids:
        if rid in seen:
            continue
        seen.add(rid)
        ordered_ids.append(rid)

    if ordered_ids:
        existing = (
            await session.execute(
                select(Rubric.id).where(Rubric.id.in_(ordered_ids))
            )
        ).scalars().all()
        existing_set = set(existing)
        ordered_ids = [rid for rid in ordered_ids if rid in existing_set]

    await session.execute(
        delete(ArticleRubric).where(
            ArticleRubric.article_id == article.id,
            ArticleRubric.source == ArticleRubricSource.HUMAN,
        )
    )
    for rid in ordered_ids:
        session.add(
            ArticleRubric(
                article_id=article.id,
                rubric_id=rid,
                source=ArticleRubricSource.HUMAN,
                confidence=None,
                rank=None,
            )
        )
    article.human_rubric_id = ordered_ids[0] if ordered_ids else None
    return ordered_ids


@router.put("/{article_id}/rubrics", response_model=list[ArticleRubricOut])
async def set_human_rubrics(
    article_id: int,
    payload: HumanRubricsPayload,
    session: AsyncSession = Depends(get_session),
) -> list[ArticleRubricOut]:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    await _replace_human_rubrics(session, article, payload.rubric_ids)
    article.reviewed_by_human = True
    await session.commit()
    return await _load_article_rubrics(session, article_id)


@router.delete(
    "/{article_id}/rubrics/{rubric_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_human_rubric(
    article_id: int,
    rubric_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    await session.execute(
        delete(ArticleRubric).where(
            ArticleRubric.article_id == article_id,
            ArticleRubric.rubric_id == rubric_id,
            ArticleRubric.source == ArticleRubricSource.HUMAN,
        )
    )
    remaining = (
        await session.execute(
            select(ArticleRubric.rubric_id)
            .where(
                ArticleRubric.article_id == article_id,
                ArticleRubric.source == ArticleRubricSource.HUMAN,
            )
            .order_by(ArticleRubric.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    article.human_rubric_id = remaining
    await session.commit()
