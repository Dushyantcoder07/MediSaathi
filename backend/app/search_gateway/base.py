"""The interface every web search provider adapter implements."""

from abc import ABC, abstractmethod

from app.search_gateway.types import SearchHit, SearchRequest


class SearchProvider(ABC):
    """Adapter for one web search service."""

    #: Registry name, for example "tavily".
    name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """True when the adapter has what it needs to send a request (for example an API key)."""

    @abstractmethod
    def search(self, request: SearchRequest) -> list[SearchHit]:
        """Run the search and return hits that include page text.

        Raises SearchUnavailable for every failure: not configured, timeout, connection
        problem, rejected key, rate limit, server error, or an unusable response.
        """
