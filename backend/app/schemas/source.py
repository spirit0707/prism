from datetime import datetime

from pydantic import BaseModel, ConfigDict, HttpUrl


class SourceBase(BaseModel):
    name: str
    url: HttpUrl
    type: str = "rss"
    enabled: bool = True


class SourceCreate(SourceBase):
    pass


class SourceUpdate(BaseModel):
    name: str | None = None
    url: HttpUrl | None = None
    enabled: bool | None = None


class SourceOut(SourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_fetched_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
