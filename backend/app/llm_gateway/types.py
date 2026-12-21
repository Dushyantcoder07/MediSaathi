"""Plain data types and error classes shared by the LLM gateway and its providers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class JsonMode(StrEnum):
    """How the model is asked for JSON, from strongest to weakest."""

    JSON_SCHEMA = "json_schema"  # the API enforces a strict schema
    JSON_OBJECT = "json_object"  # the API guarantees syntactically valid JSON
    PROMPT = "prompt"  # no API support; the instructions are in the prompt only


@dataclass(frozen=True)
class ProviderCapabilities:
    """What a provider can do. Declared per preset, not discovered at run time."""

    json_schema: bool = False
    json_object: bool = False
    system_role: bool = True


@dataclass(frozen=True)
class LLMRequest:
    """One call to the model. `purpose` is used for logging only."""

    purpose: str  # extraction, pack_extraction, web_details, or translation
    system: str
    user: str
    json_schema: dict[str, Any] | None = None
    max_output_tokens: int = 4096
    timeout_s: float | None = None  # None means the gateway default (LLM_TIMEOUT_SECONDS)


@dataclass(frozen=True)
class LLMResponse:
    """The raw answer of a provider."""

    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: int = 0


@dataclass(frozen=True)
class JsonResult:
    """A parsed JSON object plus which provider, model, and mode produced it."""

    data: dict[str, Any]
    provider: str
    model: str
    mode: JsonMode


class LLMError(Exception):
    """Base class of every error the gateway raises. Messages never contain prompts or answers."""


class LLMNotConfigured(LLMError):
    """No provider is selected, its name is not registered, or its key or model is missing."""


class LLMAuthError(LLMError):
    """The provider rejected the API key (HTTP 401 or 403)."""


class LLMRateLimited(LLMError):
    """The provider is rate limiting (HTTP 429). `retry_after` is in seconds when given."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class LLMUnavailable(LLMError):
    """Network failure, timeout, HTTP 5xx, or any other answer that is not usable."""


class LLMModeRejected(LLMUnavailable):
    """HTTP 400 that mentions `response_format`. The gateway reacts by using a weaker mode."""


class LLMInvalidJson(LLMError):
    """The answer contains no JSON object."""
