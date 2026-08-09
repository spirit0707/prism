from app.services.sources.base import SourceAdapter

_ADAPTERS: dict[str, SourceAdapter] = {}


def register_adapter(adapter: SourceAdapter) -> None:
    _ADAPTERS[adapter.source_type] = adapter


def get_adapter(source_type: str) -> SourceAdapter:
    if source_type not in _ADAPTERS:
        raise ValueError(f"Unknown source type: {source_type!r}")
    return _ADAPTERS[source_type]
