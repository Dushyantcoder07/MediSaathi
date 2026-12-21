"""Adapter for any server that offers the OpenAI chat-completions API.

OpenAI, Groq, Gemini, and custom servers are presets of this one class (see presets.py).
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..base import LLMProvider, build_system_prompt
from ..presets import PRESETS, resolve_settings
from ..types import (
    JsonMode,
    LLMAuthError,
    LLMModeRejected,
    LLMRateLimited,
    LLMRequest,
    LLMResponse,
    LLMUnavailable,
    ProviderCapabilities,
)


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        capabilities: ProviderCapabilities,
        *,
        requires_key: bool = True,
        timeout_s: float = 60,
        client: httpx.Client | None = None,
    ):
        self.name = name
        self.base_url = base_url.strip()
        self.model = model.strip()
        self.capabilities = capabilities
        self._api_key = api_key.strip()
        self._requires_key = requires_key
        self._timeout_s = timeout_s
        self._client = client  # tests pass a client with httpx.MockTransport

    def __repr__(self) -> str:  # never show the key
        return f"OpenAICompatibleProvider(name={self.name!r}, model={self.model!r})"

    def is_configured(self) -> bool:
        return bool(self.base_url and self.model and (self._api_key or not self._requires_key))

    # -- request building -------------------------------------------------------------

    @property
    def url(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"

    def _headers(self) -> dict[str, str]:
        # The key is sent only to the configured base URL.
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    def _body(self, request: LLMRequest, json_mode: JsonMode) -> dict[str, Any]:
        system = build_system_prompt(request, json_mode)
        if self.capabilities.system_role:
            messages = [{"role": "system", "content": system}, {"role": "user", "content": request.user}]
        else:
            messages = [{"role": "user", "content": f"{system}\n\n{request.user}"}]
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": request.max_output_tokens,
        }
        if json_mode is JsonMode.JSON_SCHEMA and request.json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": request.json_schema, "strict": True},
            }
        elif json_mode is not JsonMode.PROMPT:
            body["response_format"] = {"type": "json_object"}
        return body

    # -- call and error mapping -------------------------------------------------------

    def complete(self, request: LLMRequest, json_mode: JsonMode) -> LLMResponse:
        timeout = request.timeout_s or self._timeout_s
        started = time.perf_counter()
        try:
            if self._client is not None:
                response = self._client.post(
                    self.url, json=self._body(request, json_mode), headers=self._headers(), timeout=timeout
                )
            else:
                with httpx.Client() as client:
                    response = client.post(
                        self.url, json=self._body(request, json_mode), headers=self._headers(), timeout=timeout
                    )
        except httpx.TimeoutException as exc:
            raise LLMUnavailable("The AI service did not answer in time.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable("The AI service could not be reached.") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        self._raise_for_status(response)
        return self._parse(response, latency_ms)

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        if status in (401, 403):
            raise LLMAuthError("The AI key was rejected.")
        if status == 429:
            raise LLMRateLimited("The AI service is busy.", _retry_after(response))
        # Error messages carry the status code only, never the body, which could echo the prompt.
        if status == 400 and "response_format" in response.text.lower():
            raise LLMModeRejected("The AI service does not accept the requested JSON mode (HTTP 400).")
        raise LLMUnavailable(f"The AI service returned an error (HTTP {status}).")

    def _parse(self, response: httpx.Response, latency_ms: int) -> LLMResponse:
        try:
            payload = response.json()
            text = payload["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable("The AI service sent an answer in an unexpected format.") from exc
        if text is None:  # for example a refusal or a filtered answer
            text = ""
        if not isinstance(text, str):
            raise LLMUnavailable("The AI service sent an answer in an unexpected format.")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return LLMResponse(
            text=text,
            model=str(payload.get("model") or self.model),
            prompt_tokens=_as_int(usage.get("prompt_tokens")),
            completion_tokens=_as_int(usage.get("completion_tokens")),
            latency_ms=latency_ms,
        )


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds from a numeric Retry-After header; an HTTP date is ignored."""
    try:
        return max(0.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        return None


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def build_provider(name: str, settings: Any, client: httpx.Client | None = None) -> OpenAICompatibleProvider:
    """Create the adapter for the preset `name` from the application settings."""
    preset = PRESETS[name]
    resolved = resolve_settings(preset, settings)
    return OpenAICompatibleProvider(
        name=preset.name,
        base_url=resolved.base_url,
        api_key=resolved.api_key,
        model=resolved.model,
        capabilities=preset.capabilities,
        requires_key=preset.requires_key,
        timeout_s=getattr(settings, "llm_timeout_seconds", 60),
        client=client,
    )
