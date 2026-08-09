from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Article, CollectorConfig
from app.models.article import ArticleStatus

from app.services.labeling_control import is_paused, set_paused

router = APIRouter(prefix="/system", tags=["system"])

PENDING_LABEL_STATUSES = (ArticleStatus.DEDUPED, "labeling")


@router.get("/labeling/status")
async def labeling_status() -> dict:
    return {"paused": is_paused()}


@router.post("/labeling/pause")
async def labeling_pause() -> dict:
    set_paused(True)
    return {"paused": True}


@router.post("/labeling/resume")
async def labeling_resume(session: AsyncSession = Depends(get_session)) -> dict:
    set_paused(False)

    await session.execute(
        update(Article)
        .where(Article.status == "labeling")
        .values(status=ArticleStatus.DEDUPED)
    )
    await session.commit()

    rows = await session.execute(
        select(Article.id).where(Article.status.in_(PENDING_LABEL_STATUSES))
    )
    article_ids = [aid for (aid,) in rows.all()]

    if article_ids:
        from app.workers.tasks.label import label_article
        for aid in article_ids:
            label_article.delay(aid)

    return {"paused": False, "requeued": len(article_ids)}


class CollectorConfigOut(BaseModel):
    enabled: bool
    interval_minutes: int
    max_entries_per_source: int | None = None
    last_run_at: datetime | None = None


class CollectorConfigIn(BaseModel):
    enabled: bool | None = None
    interval_minutes: int | None = Field(None, ge=1, le=24 * 60)
    max_entries_per_source: int | None = Field(None, ge=1, le=200)


@router.get("/collector/config", response_model=CollectorConfigOut)
async def get_collector_config(session: AsyncSession = Depends(get_session)) -> CollectorConfig:
    try:
        cfg = await session.get(CollectorConfig, 1)
    except (ProgrammingError, OperationalError):
        raise HTTPException(
            status_code=503,
            detail="collector_config table is missing. Apply migrations (alembic upgrade head) and restart backend/beat.",
        ) from None
    if cfg is None:
        cfg = CollectorConfig(id=1, enabled=False, interval_minutes=60, max_entries_per_source=None)
        session.add(cfg)
        await session.commit()
        await session.refresh(cfg)
    return cfg


@router.patch("/collector/config", response_model=CollectorConfigOut)
async def update_collector_config(
    payload: CollectorConfigIn,
    session: AsyncSession = Depends(get_session),
) -> CollectorConfig:
    try:
        cfg = await session.get(CollectorConfig, 1)
    except (ProgrammingError, OperationalError):
        raise HTTPException(
            status_code=503,
            detail="collector_config table is missing. Apply migrations (alembic upgrade head) and restart backend/beat.",
        ) from None
    if cfg is None:
        cfg = CollectorConfig(id=1, enabled=False, interval_minutes=60, max_entries_per_source=None)
        session.add(cfg)
        await session.flush()

    if payload.enabled is not None:
        cfg.enabled = bool(payload.enabled)
    if payload.interval_minutes is not None:
        cfg.interval_minutes = int(payload.interval_minutes)
    if payload.max_entries_per_source is not None:
        cfg.max_entries_per_source = int(payload.max_entries_per_source)


    await session.commit()
    await session.refresh(cfg)
    return cfg
