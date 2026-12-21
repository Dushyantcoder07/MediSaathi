"""The object the rest of the application uses for web search."""

from app.config import Settings
from app.search_gateway import registry
from app.search_gateway.base import SearchProvider
from app.search_gateway.types import (
    SearchHit,
    SearchRequest,
    SearchUnavailable,
    UnavailableReason,
)


class SearchGateway:
    """Wraps the selected provider and the WEB_LOOKUP_ENABLED switch.

    ``provider`` is None when the configured provider name is not registered.
    """

    def __init__(
        self,
        provider: SearchProvider | None,
        *,
        enabled: bool,
        default_timeout_s: float = 30.0,
    ):
        self._provider = provider
        self._enabled = enabled
        #: Value of SEARCH_TIMEOUT_SECONDS, for callers that build a SearchRequest.
        self.default_timeout_s = default_timeout_s

    @property
    def provider_name(self) -> str:
        return self._provider.name if self._provider else ""

    def is_configured(self) -> bool:
        return self._enabled and self._provider is not None and self._provider.is_configured()

    def search(self, request: SearchRequest) -> list[SearchHit]:
        """Run the search. Raises SearchUnavailable when it cannot be completed."""
        if not self.is_configured():
            raise SearchUnavailable(UnavailableReason.NOT_CONFIGURED)
        assert self._provider is not None  # guaranteed by is_configured()
        return self._provider.search(request)


def get_search_gateway(settings: Settings | None = None) -> SearchGateway:
    """Build the gateway for the SEARCH_PROVIDER named in the settings (read from the
    environment when ``settings`` is not given). Never raises for a wrong provider name."""
    settings = settings or Settings.from_env()
    provider = registry.create(settings.search_provider, settings)
    return SearchGateway(
        provider,
        enabled=settings.web_lookup_enabled,
        default_timeout_s=float(settings.search_timeout_seconds),
    )
