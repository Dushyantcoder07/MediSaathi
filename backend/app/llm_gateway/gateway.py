"""The gateway: chooses the JSON mode, calls the provider, and returns the parsed JSON object.

The gateway does not validate domain schemas. Callers validate the returned dict themselves.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from app.config import Settings

from . import registry
from .base import LLMProvider
from .json_extract import extract_json
from .types import (
    JsonMode,
    JsonResult,
    LLMAuthError,
    LLMError,
    LLMInvalidJson,
    LLMModeRejected,
    LLMNotConfigured,
    LLMRateLimited,
    LLMRequest,
    LLMResponse,
    LLMUnavailable,
    ProviderCapabilities,
)

logger = logging.getLogger("app.llm_gateway")

# Strongest first. A downgrade moves one step to the right.
_MODE_ORDER = [JsonMode.JSON_SCHEMA, JsonMode.JSON_OBJECT, JsonMode.PROMPT]

# (provider name, model) -> strongest mode that still works. Lasts until the process ends.
_mode_ceiling: dict[tuple[str, str], JsonMode] = {}


def reset_mode_memory() -> None:
    """Forget remembered downgrades. Used by tests."""
    _mode_ceiling.clear()


def parse_json_mode_override(value: JsonMode | str | None) -> JsonMode | None:
    """Turn the LLM_JSON_MODE setting into a mode. None, empty, "auto", or an unknown value
    mean no override."""
    if value is None:
        return None
    try:
        return JsonMode(str(value).strip().lower())
    except ValueError:
        return None


def choose_json_mode(
    capabilities: ProviderCapabilities, override: JsonMode | str | None, has_schema: bool
) -> JsonMode:
    """Pure function. An explicit override wins. Otherwise use the strongest supported mode."""
    forced = parse_json_mode_override(override)
    if forced is not None:
        return forced
    if has_schema and capabilities.json_schema:
        return JsonMode.JSON_SCHEMA
    if capabilities.json_object:
        return JsonMode.JSON_OBJECT
    return JsonMode.PROMPT


def _weaker(mode: JsonMode) -> JsonMode | None:
    index = _MODE_ORDER.index(mode)
    return _MODE_ORDER[index + 1] if index + 1 < len(_MODE_ORDER) else None


def _apply_ceiling(mode: JsonMode, ceiling: JsonMode | None) -> JsonMode:
    if ceiling is None:
        return mode
    return _MODE_ORDER[max(_MODE_ORDER.index(mode), _MODE_ORDER.index(ceiling))]


class LLMGateway:
    """One provider-neutral entry point. `provider` is None when no usable name is configured."""

    def __init__(
        self,
        provider: LLMProvider | None,
        json_mode_override: JsonMode | str | None = None,
        requested_name: str = "",
    ):
        self._provider = provider
        self._override = parse_json_mode_override(json_mode_override)
        self._requested_name = requested_name

    @property
    def provider_name(self) -> str:
        """Name of the active provider, or the requested name when it is not registered."""
        return self._provider.name if self._provider else self._requested_name

    @property
    def model(self) -> str:
        return self._provider.model if self._provider else ""

    def is_configured(self) -> bool:
        return self._provider is not None and self._provider.is_configured()

    def complete_json(self, request: LLMRequest) -> JsonResult:
        provider = self._require_provider()
        mode = self._first_mode(provider, request)
        try:
            response = self._call(provider, request, mode)
        except LLMModeRejected:
            weaker = _weaker(mode)
            if weaker is None:
                raise LLMUnavailable("The AI service rejected the request.") from None
            # Downgrade once. The weaker mode is remembered after it works, so later calls
            # skip the failing mode.
            mode = weaker
            try:
                response = self._call(provider, request, mode)
            except LLMModeRejected:
                raise LLMUnavailable("The AI service rejected the request.") from None
            _mode_ceiling[(provider.name, provider.model)] = mode
        return self._parse(provider, request, response, mode)

    # -- helpers ----------------------------------------------------------------------

    def _require_provider(self) -> LLMProvider:
        if self._provider is None:
            if not self._requested_name:
                raise LLMNotConfigured("No AI provider is selected.")
            raise LLMNotConfigured(
                f"AI provider '{self._requested_name}' is not registered. "
                f"Registered: {', '.join(registry.registered_names())}."
            )
        if not self._provider.is_configured():
            raise LLMNotConfigured(f"AI provider '{self._provider.name}' is missing its key, model, or URL.")
        return self._provider

    def _first_mode(self, provider: LLMProvider, request: LLMRequest) -> JsonMode:
        mode = choose_json_mode(provider.capabilities, self._override, request.json_schema is not None)
        if mode is JsonMode.JSON_SCHEMA and request.json_schema is None:
            mode = JsonMode.JSON_OBJECT  # a strict schema cannot be sent without a schema
        return _apply_ceiling(mode, _mode_ceiling.get((provider.name, provider.model)))

    def _call(self, provider: LLMProvider, request: LLMRequest, mode: JsonMode) -> LLMResponse:
        """One provider call. Logs purpose, provider, model, mode, status, latency, and tokens."""
        started = time.perf_counter()
        try:
            response = provider.complete(request, mode)
        except LLMError as exc:
            self._log(provider, request, mode, _status_of(exc), started)
            raise
        self._log(provider, request, mode, "ok", started, response)
        return response

    def _parse(
        self, provider: LLMProvider, request: LLMRequest, response: LLMResponse, mode: JsonMode
    ) -> JsonResult:
        try:
            data = extract_json(response.text)
        except LLMInvalidJson:
            logger.warning(
                "llm_json purpose=%s provider=%s model=%s status=invalid_json",
                request.purpose,
                provider.name,
                response.model,
            )
            raise
        return JsonResult(data=data, provider=provider.name, model=response.model, mode=mode)

    @staticmethod
    def _log(
        provider: LLMProvider,
        request: LLMRequest,
        mode: JsonMode,
        status: str,
        started: float,
        response: LLMResponse | None = None,
    ) -> None:
        # Only metadata is logged. Prompts and answers must never reach the log (Req 27.9).
        logger.log(
            logging.INFO if status == "ok" else logging.WARNING,
            "llm_call purpose=%s provider=%s model=%s mode=%s status=%s latency_ms=%d "
            "prompt_tokens=%s completion_tokens=%s",
            request.purpose,
            provider.name,
            response.model if response else provider.model,
            mode.value,
            status,
            int((time.perf_counter() - started) * 1000),
            response.prompt_tokens if response else None,
            response.completion_tokens if response else None,
        )


def _status_of(exc: LLMError) -> str:
    if isinstance(exc, LLMAuthError):
        return "auth_error"
    if isinstance(exc, LLMRateLimited):
        return "rate_limited"
    if isinstance(exc, LLMModeRejected):
        return "mode_rejected"
    if isinstance(exc, LLMNotConfigured):
        return "not_configured"
    return "unavailable"


def get_gateway(settings: Settings | None = None) -> LLMGateway:
    """Build the gateway for the provider named in LLM_PROVIDER.

    An empty or unregistered name does not raise: the gateway reports `is_configured() is False`
    and `complete_json` raises LLMNotConfigured.
    """
    settings = settings or Settings.from_env()
    name = (settings.llm_provider or "").strip().lower()
    provider: LLMProvider | None = None
    if name and registry.is_registered(name):
        provider = registry.create(name, settings)
    override = settings.llm_json_mode
    if override and override.strip().lower() != "auto" and parse_json_mode_override(override) is None:
        logger.warning("LLM_JSON_MODE has an unknown value and is ignored; using auto.")
    return LLMGateway(provider, json_mode_override=override, requested_name=name)
