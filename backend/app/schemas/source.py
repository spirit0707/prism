from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class SourceBase(BaseModel):
    name: str
    type: str = "rss"
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class SourceCreate(SourceBase):
    url: HttpUrl | None = None

    @model_validator(mode="after")
    def validate_type_requirements(self) -> "SourceCreate":
        if self.type == "rss" and not self.url:
            raise ValueError("RSS source requires url")
        if self.type == "web" and not self.url and not (self.config.get("seed_urls") or self.config.get("sitemap_url")):
            raise ValueError("Web source requires url or seed_urls/sitemap_url in config")
        if self.type == "api" and not self.url and not self.config.get("endpoint"):
            raise ValueError("API source requires url or endpoint in config")
        return self


class SourceUpdate(BaseModel):
    name: str | None = None
    url: HttpUrl | None = None
    enabled: bool | None = None
    config: dict[str, Any] | None = None


class SourceOut(SourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str | None
    last_fetched_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


SourceType = Literal["rss", "web", "api", "manual"]

API_PRESET_OUT = {
    "arxiv": {
        "preset": "arxiv",
        "endpoint": "http://export.arxiv.org/api/query",
        "params": {"search_query": "all:machine learning", "max_results": 20},
    },
    "github_releases": {
        "preset": "github_releases",
        "endpoint": "https://api.github.com/repos/OWNER/REPO/releases",
    },
}
