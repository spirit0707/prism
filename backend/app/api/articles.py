from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Article
from app.schemas.article import ArticleDetail, ArticleListItem

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("", response_model=list[ArticleListItem])
async def list_articles(
    source_id: int | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> list[Article]:
    query = select(Article).order_by(Article.published_at.desc().nulls_last(), Article.id.desc())
    if source_id is not None:
        query = query.where(Article.source_id == source_id)
    if status:
        query = query.where(Article.status == status)
    query = query.limit(limit).offset(offset)
    result = await session.execute(query)
    return list(result.scalars().all())


@router.get("/{article_id}", response_model=ArticleDetail)
async def get_article(
    article_id: int, session: AsyncSession = Depends(get_session)
) -> Article:
    article = await session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    return article
