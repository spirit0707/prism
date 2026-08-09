from app.services.sources.base import FetchedDocument, SourceAdapter
from app.services.sources.registry import get_adapter, register_adapter

__all__ = ["FetchedDocument", "SourceAdapter", "get_adapter", "register_adapter"]
