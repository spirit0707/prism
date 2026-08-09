import hashlib
import re
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree

import httpx

from app.models import Source
from app.services.content_extractor import extract_article
from app.services.sources.base import FetchedDocument, SourceAdapter

SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class WebSourceAdapter:
    source_type = "web"

    def fetch(self, source: Source, *, max_items: int | None = None) -> list[FetchedDocument]:
        cfg = source.config or {}
        mode = cfg.get("mode", "urls")
        if mode == "sitemap":
            urls = _urls_from_sitemap(cfg)
        else:
            urls = list(cfg.get("seed_urls") or [])
            if source.url and source.url not in urls:
                urls.insert(0, source.url)

        allow = [re.compile(p) for p in (cfg.get("url_allow_patterns") or [])]
        if allow:
            urls = [u for u in urls if any(p.search(u) for p in allow)]

        if max_items is not None and max_items > 0:
            urls = urls[:max_items]

        docs: list[FetchedDocument] = []
        for url in urls:
            raw_html, clean = extract_article(url)
            if not clean and not raw_html:
                continue
            external_id = hashlib.sha256(url.encode()).hexdigest()
            docs.append(
                FetchedDocument(
                    external_id=external_id,
                    title=_title_from_url(url),
                    content_raw=raw_html,
                    content_clean=clean,
                    canonical_url=url,
                    ingest_kind="crawl",
                    metadata={"mode": mode},
                )
            )
        return docs


def _title_from_url(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    if path:
        return path.split("/")[-1].replace("-", " ").replace("_", " ") or url
    return url


def _urls_from_sitemap(cfg: dict) -> list[str]:
    sitemap_url = cfg.get("sitemap_url")
    if not sitemap_url:
        raise ValueError("web sitemap mode requires sitemap_url in config")
    resp = httpx.get(sitemap_url, timeout=15.0, follow_redirects=True)
    resp.raise_for_status()
    root = ElementTree.fromstring(resp.content)
    urls: list[str] = []
    for loc in root.findall(".//sm:loc", SITEMAP_NS):
        if loc.text:
            urls.append(loc.text.strip())
    if not urls:
        for loc in root.findall(".//{*}loc"):
            if loc.text:
                urls.append(loc.text.strip())
    base = "{uri.scheme}://{uri.netloc}".format(uri=urlparse(sitemap_url))
    return [urljoin(base, u) if not u.startswith("http") else u for u in urls]
