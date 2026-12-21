"""Provider registry: maps a provider name to a factory that builds the provider from settings.

Callers never name a vendor. They ask `get_gateway()`, which looks the configured name up here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .base import LLMProvider
from .types import LLMNotConfigured

# A factory receives the application settings and returns a provider.
ProviderFactory = Callable[[Any], LLMProvider]

_factories: dict[str, ProviderFactory] = {}


def _key(name: str) -> str:
    return name.strip().lower()


def register(name: str, factory: ProviderFactory, *, replace: bool = False) -> None:
    """Add a provider under `name` (case-insensitive). Re-using a name needs `replace=True`."""
    key = _key(name)
    if not key:
        raise ValueError("A provider name is required.")
    if key in _factories and not replace:
        raise ValueError(f"LLM provider '{key}' is already registered.")
    _factories[key] = factory


def unregister(name: str) -> None:
    """Remove a provider. Missing names are ignored. Mainly useful in tests."""
    _factories.pop(_key(name), None)


def is_registered(name: str) -> bool:
    return _key(name) in _factories


def registered_names() -> list[str]:
    """Registered provider names in alphabetical order, for logs and the health endpoint."""
    return sorted(_factories)


def create(name: str, settings: Any) -> LLMProvider:
    """Build the provider registered under `name`. Raises LLMNotConfigured for an unknown name."""
    factory = _factories.get(_key(name))
    if factory is None:
        raise LLMNotConfigured(
            f"AI provider '{name}' is not registered. Registered: {', '.join(registered_names())}."
        )
    return factory(settings)
