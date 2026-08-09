from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Source
from app.schemas.source import API_PRESET_OUT, SourceCreate, SourceOut, SourceUpdate

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("", response_model=list[SourceOut])
async def list_sources(session: AsyncSession = Depends(get_session)) -> list[Source]:
    result = await session.execute(select(Source).order_by(Source.id))
    return list(result.scalars().all())


@router.get("/api-presets")
async def list_api_presets() -> dict:
    return API_PRESET_OUT


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
async def create_source(
    payload: SourceCreate, session: AsyncSession = Depends(get_session)
) -> Source:
    source = Source(
        name=payload.name,
        url=str(payload.url) if payload.url else None,
        type=payload.type,
        config=payload.config,
        enabled=payload.enabled,
    )
    session.add(source)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Source with this type+url already exists")
    await session.refresh(source)
    return source


@router.patch("/{source_id}", response_model=SourceOut)
async def update_source(
    source_id: int, payload: SourceUpdate, session: AsyncSession = Depends(get_session)
) -> Source:
    source = await session.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    data = payload.model_dump(exclude_unset=True)
    if "url" in data:
        data["url"] = str(data["url"]) if data["url"] is not None else None
    for key, value in data.items():
        setattr(source, key, value)
    await session.commit()
    await session.refresh(source)
    return source


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(source_id: int, session: AsyncSession = Depends(get_session)) -> None:
    source = await session.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.type == "manual":
        raise HTTPException(status_code=400, detail="Cannot delete the built-in manual import source")
    await session.delete(source)
    await session.commit()


@router.post("/{source_id}/fetch", status_code=status.HTTP_202_ACCEPTED)
async def trigger_fetch(
    source_id: int,
    limit: int | None = Query(None, ge=1, le=200, description="Max items to ingest"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    source = await session.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.type == "manual":
        raise HTTPException(
            status_code=400,
            detail="Manual sources use POST /documents/import instead of fetch",
        )
    from app.workers.tasks.fetch import fetch_source

    task = fetch_source.delay(source_id, max_entries=limit)
    return {"task_id": task.id, "source_id": source_id}


@router.post("/fetch-all", status_code=status.HTTP_202_ACCEPTED)
async def trigger_fetch_all(
    limit: int | None = Query(None, ge=1, le=200, description="Max items per source"),
) -> dict:
    from app.workers.tasks.fetch import fetch_all_sources

    task = fetch_all_sources.delay(max_entries=limit)
    return {"task_id": task.id}
