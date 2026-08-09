from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import KeywordList
from app.schemas.keyword_list import (
    KeywordListCreate,
    KeywordListOut,
    KeywordListUpdate,
)

router = APIRouter(prefix="/keyword-lists", tags=["keyword-lists"])


@router.get("", response_model=list[KeywordListOut])
async def list_keyword_lists(session: AsyncSession = Depends(get_session)) -> list[KeywordList]:
    result = await session.execute(select(KeywordList).order_by(KeywordList.kind, KeywordList.id))
    return list(result.scalars().all())


@router.post("", response_model=KeywordListOut, status_code=status.HTTP_201_CREATED)
async def create_keyword_list(
    payload: KeywordListCreate, session: AsyncSession = Depends(get_session)
) -> KeywordList:
    kl = KeywordList(**payload.model_dump())
    session.add(kl)
    await session.commit()
    await session.refresh(kl)
    return kl


@router.patch("/{kl_id}", response_model=KeywordListOut)
async def update_keyword_list(
    kl_id: int, payload: KeywordListUpdate, session: AsyncSession = Depends(get_session)
) -> KeywordList:
    kl = await session.get(KeywordList, kl_id)
    if kl is None:
        raise HTTPException(status_code=404, detail="Keyword list not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(kl, key, value)
    await session.commit()
    await session.refresh(kl)
    return kl


@router.delete("/{kl_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword_list(kl_id: int, session: AsyncSession = Depends(get_session)) -> None:
    kl = await session.get(KeywordList, kl_id)
    if kl is None:
        raise HTTPException(status_code=404, detail="Keyword list not found")
    await session.delete(kl)
    await session.commit()
