from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import PromptTemplate
from app.schemas.prompt import PromptTemplateCreateVersion, PromptTemplateOut, PromptTemplateUpdate

router = APIRouter(prefix="/prompts", tags=["prompts"])


@router.get("", response_model=list[PromptTemplateOut])
async def list_prompts(session: AsyncSession = Depends(get_session)) -> list[PromptTemplate]:
    result = await session.execute(select(PromptTemplate).order_by(PromptTemplate.id.asc()))
    return list(result.scalars().all())


@router.get("/{key}", response_model=PromptTemplateOut)
async def get_prompt(key: str, session: AsyncSession = Depends(get_session)) -> PromptTemplate:
    result = await session.execute(
        select(PromptTemplate)
        .where(PromptTemplate.key == key)
        .where(PromptTemplate.is_active.is_(True))
        .order_by(PromptTemplate.version.desc())
    )
    prompt = result.scalar_one_or_none()
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return prompt


@router.patch("/{key}/{version}", response_model=PromptTemplateOut)
async def update_prompt(
    key: str, version: int, payload: PromptTemplateUpdate, session: AsyncSession = Depends(get_session)
) -> PromptTemplate:
    result = await session.execute(
        select(PromptTemplate)
        .where(PromptTemplate.key == key)
        .where(PromptTemplate.version == version)
    )
    prompt = result.scalar_one_or_none()
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")

    patch = payload.model_dump(exclude_unset=True)
    for field, value in patch.items():
        setattr(prompt, field, value)

    await session.commit()
    await session.refresh(prompt)
    return prompt


@router.post("/{key}/versions", response_model=PromptTemplateOut)
async def create_prompt_version(
    key: str, payload: PromptTemplateCreateVersion, session: AsyncSession = Depends(get_session)
) -> PromptTemplate:
    max_version = await session.scalar(
        select(PromptTemplate.version)
        .where(PromptTemplate.key == key)
        .order_by(PromptTemplate.version.desc())
        .limit(1)
    )
    next_version = (max_version or 0) + 1

    if payload.activate:
        await session.execute(
            sa_update(PromptTemplate)
            .where(PromptTemplate.key == key)
            .values(is_active=False)
        )

    prompt = PromptTemplate(
        key=key,
        version=next_version,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        is_active=payload.activate,
    )
    session.add(prompt)
    await session.commit()
    await session.refresh(prompt)
    return prompt


@router.post("/{key}/activate/{version}", response_model=PromptTemplateOut)
async def activate_prompt_version(
    key: str, version: int, session: AsyncSession = Depends(get_session)
) -> PromptTemplate:
    result = await session.execute(
        select(PromptTemplate)
        .where(PromptTemplate.key == key)
        .where(PromptTemplate.version == version)
    )
    prompt = result.scalar_one_or_none()
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt version not found")

    await session.execute(
        sa_update(PromptTemplate)
        .where(PromptTemplate.key == key)
        .values(is_active=False)
    )
    prompt.is_active = True
    await session.commit()
    await session.refresh(prompt)
    return prompt
