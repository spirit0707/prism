from app.services.sources.api_adapter import ApiSourceAdapter
from app.services.sources.registry import register_adapter
from app.services.sources.rss import RssSourceAdapter
from app.services.sources.web import WebSourceAdapter


def bootstrap_adapters() -> None:
    register_adapter(RssSourceAdapter())
    register_adapter(WebSourceAdapter())
    register_adapter(ApiSourceAdapter())
