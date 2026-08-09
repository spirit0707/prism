from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from app.models import Source


@dataclass(frozen=True)
class FetchedDocument:
    external_id: str
    title: str
    content_raw: str | None = None
    content_clean: str | None = None
    canonical_url: str | None = None
    published_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    ingest_kind: str = "rss"


class SourceAdapter(Protocol):
    source_type: str

    def fetch(self, source: Source, *, max_items: int | None = None) -> list[FetchedDocument]: ...
