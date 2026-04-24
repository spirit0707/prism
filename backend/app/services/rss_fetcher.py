from dataclasses import dataclass
from datetime import datetime, timezone

import feedparser
from dateutil import parser as date_parser


@dataclass
class RSSEntry:
    guid: str | None
    url: str
    title: str
    summary: str | None
    published_at: datetime | None


def fetch_feed(url: str, etag: str | None = None) -> tuple[list[RSSEntry], str | None]:
    parsed = feedparser.parse(url, etag=etag)
    new_etag = getattr(parsed, "etag", None)
    entries: list[RSSEntry] = []
    for entry in parsed.entries:
        link = entry.get("link")
        if not link:
            continue
        entries.append(
            RSSEntry(
                guid=entry.get("id") or entry.get("guid"),
                url=link,
                title=entry.get("title", "").strip() or link,
                summary=entry.get("summary"),
                published_at=_parse_date(entry),
            )
        )
    return entries, new_etag


def _parse_date(entry) -> datetime | None:
    for field in ("published", "updated", "created"):
        value = entry.get(field)
        if not value:
            continue
        try:
            dt = date_parser.parse(value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except (ValueError, TypeError):
            continue
    return None
