"""The interface every LLM provider adapter implements."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod

from .types import JsonMode, LLMRequest, LLMResponse, ProviderCapabilities


class LLMProvider(ABC):
    """A provider adapter. It turns one LLMRequest into one HTTP call and returns the raw text."""

    name: str
    model: str
    capabilities: ProviderCapabilities

    @abstractmethod
    def is_configured(self) -> bool:
        """True when the adapter has everything it needs (URL, key, model)."""

    @abstractmethod
    def complete(self, request: LLMRequest, json_mode: JsonMode) -> LLMResponse:
        """Call the provider. Raise the errors from `types` instead of vendor-specific ones."""


def build_system_prompt(request: LLMRequest, json_mode: JsonMode) -> str:
    """System text for the chosen mode.

    In `json_schema` mode the API enforces the schema, so the system text is used as is.
    In the other modes the schema is described in words, because nothing enforces it.
    The word "JSON" must appear in the messages for some providers' `json_object` mode.
    """
    if json_mode is JsonMode.JSON_SCHEMA:
        return request.system
    lines = ["Reply with one JSON object and nothing else. Do not use code fences."]
    if request.json_schema is not None:
        lines.append("The JSON object must follow this JSON schema:")
        lines.append(json.dumps(request.json_schema, ensure_ascii=False))
    return request.system + "\n\n" + "\n".join(lines)
