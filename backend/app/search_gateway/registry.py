"""Registry that maps a provider name (the SEARCH_PROVIDER setting) to an adapter factory."""

import logging
from collections.abc import Callable

from app.config import Settings
from app.search_gateway.base import SearchProvider

logger = logging.getLogger(__name__)

SearchProviderFactory = Callable[[Settings], SearchProvider]

_factories: dict[str, SearchProviderFactory] = {}


def _key(name: str) -> str:
    return name.strip().lower()


def register(name: str, factory: SearchProviderFactory) -> None:
    """Add or replace the factory for ``name``."""
    _factories[_key(name)] = factory


def unregister(name: str) -> None:
    """Remove a provider. Missing names are ignored. Mainly useful in tests."""
    _factories.pop(_key(name), None)


def registered_names() -> list[str]:
    return sorted(_factories)


def create(name: str, settings: Settings) -> SearchProvider | None:
    """Build the provider registered under ``name``, or return None when there is none.

    An unknown name never raises, so a wrong SEARCH_PROVIDER cannot stop the application.
    """
    factory = _factories.get(_key(name))
    if factory is None:
        logger.warning(
            "Search provider is not registered (registered: %s)", ", ".join(registered_names())
        )
        return None
    return factory(settings)
