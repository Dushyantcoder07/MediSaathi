"""Built-in provider presets: default base URL, declared capabilities, and setting names.

Every preset is served by the one OpenAI-compatible adapter. Model names are never
hard-coded here; they always come from the environment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .types import ProviderCapabilities


@dataclass(frozen=True)
class Preset:
    name: str
    base_url: str  # empty means "must come from LLM_BASE_URL"
    capabilities: ProviderCapabilities
    key_setting: str  # Settings attribute with the provider-specific API key
    model_setting: str  # Settings attribute with the provider-specific model name
    requires_key: bool = True  # a local model server may run without a key


PRESETS: dict[str, Preset] = {
    "openai": Preset(
        name="openai",
        base_url="https://api.openai.com/v1",
        capabilities=ProviderCapabilities(json_schema=True, json_object=True),
        key_setting="openai_api_key",
        model_setting="openai_model",
    ),
    # Groq accepts json_object on every model, but strict json_schema only on some models.
    # Set LLM_JSON_MODE=json_schema to use strict schemas with a model that supports them.
    "groq": Preset(
        name="groq",
        base_url="https://api.groq.com/openai/v1",
        capabilities=ProviderCapabilities(json_object=True),
        key_setting="groq_api_key",
        model_setting="groq_model",
    ),
    "gemini": Preset(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        capabilities=ProviderCapabilities(json_schema=True, json_object=True),
        key_setting="gemini_api_key",
        model_setting="gemini_model",
    ),
    # Custom server (local model server, router service). Needs LLM_BASE_URL.
    "openai_compatible": Preset(
        name="openai_compatible",
        base_url="",
        capabilities=ProviderCapabilities(json_object=True),
        key_setting="llm_api_key",
        model_setting="llm_model",
        requires_key=False,
    ),
}


@dataclass(frozen=True)
class ResolvedSettings:
    base_url: str
    api_key: str
    model: str


def resolve_settings(preset: Preset, settings: Any) -> ResolvedSettings:
    """Pick the values for one preset. Only that preset's own variables are read, so several
    keys can sit in one .env file. LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL override them."""
    return ResolvedSettings(
        base_url=(getattr(settings, "llm_base_url", "") or preset.base_url).strip(),
        api_key=(getattr(settings, "llm_api_key", "") or getattr(settings, preset.key_setting, "")).strip(),
        model=(getattr(settings, "llm_model", "") or getattr(settings, preset.model_setting, "")).strip(),
    )
