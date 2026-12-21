"""Provider adapters. Only the llm_gateway package may import from here."""

from .. import registry
from ..presets import PRESETS
from .openai_compatible import build_provider


def register_builtin_providers() -> None:
    """Register `openai_compatible` and its presets (`openai`, `groq`, `gemini`)."""
    for name in PRESETS:
        if not registry.is_registered(name):
            registry.register(name, lambda settings, name=name: build_provider(name, settings))
