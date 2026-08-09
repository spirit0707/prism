import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.models import Source
from app.services.sources.base import FetchedDocument, SourceAdapter

API_PRESETS: dict[str, dict] = {
    "arxiv": {
        "endpoint": "http://export.arxiv.org/api/query",
        "method": "GET",
        "params": {"search_query": "all:machine learning", "start": 0, "max_results": 20},
        "items_path": "feed.entry",
        "fields": {
            "external_id": "id",
            "title": "title",
            "url": "id",
            "body": "summary",
            "published_at": "published",
        },
        "response_format": "atom",
    },
    "github_releases": {
        "endpoint": "https://api.github.com/repos/{owner}/{repo}/releases",
        "method": "GET",
        "headers": {"Accept": "application/vnd.github+json"},
        "items_path": "$",
        "fields": {
            "external_id": "id",
            "title": "name",
            "url": "html_url",
            "body": "body",
            "published_at": "published_at",
        },
    },
}


class ApiSourceAdapter:
    source_type = "api"

    def fetch(self, source: Source, *, max_items: int | None = None) -> list[FetchedDocument]:
        cfg = dict(source.config or {})
        preset = cfg.pop("preset", None)
        if preset and preset in API_PRESETS:
            merged = {**API_PRESETS[preset], **cfg}
            cfg = merged

        endpoint = cfg.get("endpoint") or source.url
        if not endpoint:
            raise ValueError("API source requires endpoint in config or url")

        if cfg.get("response_format") == "atom":
            return _fetch_arxiv_atom(endpoint, cfg, max_items)

        return _fetch_json_api(endpoint, cfg, max_items)


def _fetch_json_api(endpoint: str, cfg: dict, max_items: int | None) -> list[FetchedDocument]:
    method = (cfg.get("method") or "GET").upper()
    headers = cfg.get("headers") or {}
    params = dict(cfg.get("params") or {})
    page_size = int((cfg.get("pagination") or {}).get("page_size", 50))
    if max_items is not None and max_items > 0:
        page_size = min(page_size, max_items)

    items: list[Any] = []
    page = 0
    while True:
        pag = cfg.get("pagination") or {}
        if pag.get("type") == "offset":
            params[pag.get("param", "page")] = page
            if pag.get("size_param"):
                params[pag["size_param"]] = page_size

        resp = httpx.request(method, endpoint, headers=headers, params=params, timeout=30.0)
        resp.raise_for_status()
        data = resp.json()

        batch = _extract_items(data, cfg.get("items_path", "$"))
        if not batch:
            break
        items.extend(batch)
        if max_items is not None and len(items) >= max_items:
            items = items[:max_items]
            break
        if len(batch) < page_size:
            break
        page += 1
        if page > 20:
            break

    fields = cfg.get("fields") or {}
    docs: list[FetchedDocument] = []
    for item in items:
        doc = _map_item(item, fields)
        if doc:
            docs.append(doc)
    return docs


def _fetch_arxiv_atom(endpoint: str, cfg: dict, max_items: int | None) -> list[FetchedDocument]:
    import feedparser

    params = dict(cfg.get("params") or {})
    if max_items is not None:
        params["max_results"] = max_items
    parsed = feedparser.parse(endpoint, **params)
    fields = cfg.get("fields") or {}
    docs: list[FetchedDocument] = []
    for entry in parsed.entries:
        item = {
            "id": entry.get("id"),
            "title": entry.get("title", ""),
            "summary": entry.get("summary", ""),
            "published": entry.get("published"),
        }
        doc = _map_item(item, fields)
        if doc:
            docs.append(doc)
    return docs


def _extract_items(data: Any, path: str) -> list[Any]:
    if path in ("$", "", None):
        return data if isinstance(data, list) else [data]
    if path.startswith("$."):
        keys = path[2:].split(".")
        cur: Any = data
        for key in keys:
            if isinstance(cur, dict):
                cur = cur.get(key)
            else:
                return []
        if cur is None:
            return []
        return cur if isinstance(cur, list) else [cur]
    return data if isinstance(data, list) else []


def _map_item(item: dict, fields: dict) -> FetchedDocument | None:
    def get_field(key: str) -> Any:
        path = fields.get(key, key)
        if isinstance(path, str) and path.startswith("$."):
            path = path[2:]
        parts = path.split(".") if isinstance(path, str) else [path]
        cur: Any = item
        for p in parts:
            if isinstance(cur, dict):
                cur = cur.get(p)
            else:
                return None
        return cur

    external_id = get_field("external_id")
    title = get_field("title")
    if external_id is None or not title:
        return None
    ext = str(external_id)[:512]
    url = get_field("url")
    body = get_field("body")
    published = get_field("published_at")
    published_at = _parse_dt(published) if published else None
    return FetchedDocument(
        external_id=ext,
        title=str(title).strip(),
        content_raw=str(body) if body else None,
        content_clean=str(body).strip() if body else None,
        canonical_url=str(url) if url else None,
        published_at=published_at,
        ingest_kind="api",
    )


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = parsedate_to_datetime(str(value))
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        pass
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None
