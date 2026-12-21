"""Provider-neutral web search access.

Other packages import only from here and never name a search vendor:
``get_search_gateway()``, ``SearchRequest``, ``SearchHit``, and ``SearchUnavailable``.
To add a provider, write a ``SearchProvider`` adapter and ``registry.register`` it by name.
"""

from app.config import Settings
from app.search_gateway import registry
from app.search_gateway.base import SearchProvider
from app.search_gateway.gateway import SearchGateway, get_search_gateway
from app.search_gateway.providers.tavily import TavilyProvider
from app.search_gateway.types import (
    SearchHit,
    SearchRequest,
    SearchUnavailable,
    UnavailableReason,
)


def _create_tavily(settings: Settings) -> SearchProvider:
    return TavilyProvider(api_key=settings.search_api_key)


registry.register(TavilyProvider.name, _create_tavily)

__all__ = [
    "SearchGateway",
    "SearchHit",
    "SearchProvider",
    "SearchRequest",
    "SearchUnavailable",
    "UnavailableReason",
    "get_search_gateway",
    "registry",
]
