from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ArticleListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    external_id: str
    url: str | None
    title: str
    content_type: str
    ingest_kind: str
    published_at: datetime | None
    fetched_at: datetime | None
    language: str | None
    status: str
    llm_rubric_id: int | None = None
    llm_confidence: float | None = None
    human_rubric_id: int | None = None
    reviewed_by_human: bool


class ArticleRubricOut(BaseModel):

    rubric_id: int
    name: str
    color: str | None = None
    source: str
    confidence: float | None = None
    rank: int | None = None


class ArticleDetail(ArticleListItem):
    guid: str | None
    content_raw: str | None
    content_clean: str | None
    error_message: str | None
    llm_entities: dict | None = None
    human_entities: dict | None = None
    rubrics: list[ArticleRubricOut] = []
    created_at: datetime
    updated_at: datetime


class ArticleSearchHit(ArticleListItem):

    similarity: float
