"""Adapter registry — pick the source adapter for a platform."""
from typing import Annotated, Callable, Optional

from fastapi import Depends

from app.config import Settings, get_settings
from app.sources.base import SourceAdapter, UnsupportedPlatformError
from app.sources.instagram_graph import InstagramGraphAdapter
from app.sources.instagram_web import InstagramWebAdapter

AdapterFactory = Callable[[str], SourceAdapter]

_graph_adapter: Optional[InstagramGraphAdapter] = None


def _instagram(settings: Settings) -> SourceAdapter:
    global _graph_adapter
    if settings.ig_source != "graph":
        return InstagramWebAdapter(settings)
    if _graph_adapter is None:
        _graph_adapter = InstagramGraphAdapter(settings)
    return _graph_adapter


REGISTRY: dict[str, Callable[[Settings], SourceAdapter]] = {
    "instagram": _instagram,
}


def get_adapter(platform: str, settings: Settings) -> SourceAdapter:
    builder = REGISTRY.get((platform or "").lower())
    if builder is None:
        raise UnsupportedPlatformError(platform)
    return builder(settings)


def get_adapter_factory(settings: Annotated[Settings, Depends(get_settings)]) -> AdapterFactory:
    return lambda platform: get_adapter(platform, settings)
