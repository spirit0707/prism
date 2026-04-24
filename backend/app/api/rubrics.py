from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Rubric
from app.schemas.rubric import RubricCreate, RubricOut, RubricUpdate

router = APIRouter(prefix="/rubrics", tags=["rubrics"])


@router.get("", response_model=list[RubricOut])
async def list_rubrics(session: AsyncSession = Depends(get_session)) -> list[Rubric]:
    result = await session.execute(select(Rubric).order_by(Rubric.sort_order, Rubric.id))
    return list(result.scalars().all())


@router.post("", response_model=RubricOut, status_code=status.HTTP_201_CREATED)
async def create_rubric(
    payload: RubricCreate, session: AsyncSession = Depends(get_session)
) -> Rubric:
    rubric = Rubric(**payload.model_dump())
    session.add(rubric)
    await session.commit()
    await session.refresh(rubric)
    return rubric


@router.patch("/{rubric_id}", response_model=RubricOut)
async def update_rubric(
    rubric_id: int, payload: RubricUpdate, session: AsyncSession = Depends(get_session)
) -> Rubric:
    rubric = await session.get(Rubric, rubric_id)
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(rubric, key, value)
    await session.commit()
    await session.refresh(rubric)
    return rubric


@router.delete("/{rubric_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rubric(rubric_id: int, session: AsyncSession = Depends(get_session)) -> None:
    rubric = await session.get(Rubric, rubric_id)
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    await session.delete(rubric)
    await session.commit()
