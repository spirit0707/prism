import hashlib

from app.models import Source
from app.services.rss_fetcher import fetch_feed
from app.services.sources.base import FetchedDocument, SourceAdapter


class RssSourceAdapter:
    source_type = "rss"

    def fetch(self, source: Source, *, max_items: int | None = None) -> list[FetchedDocument]:
        if not source.url:
            raise ValueError("RSS source requires url")
        entries, _etag = fetch_feed(source.url, etag=source.etag)
        if max_items is not None and max_items > 0:
            entries = entries[:max_items]
        docs: list[FetchedDocument] = []
        for entry in entries:
            external_id = entry.guid or hashlib.sha256(entry.url.encode()).hexdigest()
            docs.append(
                FetchedDocument(
                    external_id=external_id[:512],
                    title=entry.title,
                    content_raw=entry.summary,
                    canonical_url=entry.url,
                    published_at=entry.published_at,
                    ingest_kind="rss",
                )
            )
        return docs


def fetch_etag(source: Source) -> str | None:
    if not source.url:
        return None
    _, new_etag = fetch_feed(source.url, etag=source.etag)
    return new_etag
