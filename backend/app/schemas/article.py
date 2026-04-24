from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ArticleListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    url: str
    title: str
    published_at: datetime | None
    fetched_at: datetime | None
    language: str | None
    status: str


class ArticleDetail(ArticleListItem):
    guid: str | None
    content_raw: str | None
    content_clean: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
