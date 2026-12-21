"""Tavily search adapter.

API reference: https://docs.tavily.com/documentation/api-reference/endpoint/search
POST https://api.tavily.com/search with an ``Authorization: Bearer <key>`` header.
The response has ``results[]`` with ``url``, ``title``, ``content`` (a short extract) and,
when ``include_raw_content`` is set, ``raw_content`` (the cleaned page text).
"""

import logging
import time
from typing import Any

import httpx

from app.search_gateway.base import SearchProvider
from app.search_gateway.types import (
    SearchHit,
    SearchRequest,
    SearchUnavailable,
    UnavailableReason,
)

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
TAVILY_MAX_RESULTS = 20  # upper limit accepted by the Tavily API

# Tavily answers 432, 433, and 434 when a plan, pay-as-you-go, or capacity limit is reached.
_LIMIT_STATUSES = {429, 432, 433, 434}


def _reason_for_status(status: int) -> UnavailableReason:
    if status in (401, 403):
        return UnavailableReason.AUTH_FAILED
    if status in _LIMIT_STATUSES:
        return UnavailableReason.RATE_LIMITED
    if status >= 500:
        return UnavailableReason.SERVER_ERROR
    return UnavailableReason.REQUEST_REJECTED


def _text_of(result: dict[str, Any]) -> str:
    """Prefer the full cleaned page text, and fall back to the short extract."""
    for key in ("raw_content", "content"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _parse_hits(body: Any) -> list[SearchHit]:
    results = body.get("results") if isinstance(body, dict) else None
    if not isinstance(results, list):
        raise SearchUnavailable(UnavailableReason.BAD_RESPONSE)
    hits: list[SearchHit] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        url = result.get("url")
        text = _text_of(result)
        if not isinstance(url, str) or not url.strip() or not text:
            continue  # a result without an address or without text is of no use
        title = result.get("title")
        hits.append(
            SearchHit(url=url.strip(), title=title.strip() if isinstance(title, str) else "", text=text)
        )
    return hits


class TavilyProvider(SearchProvider):
    name = "tavily"

    def __init__(
        self,
        api_key: str = "",
        *,
        url: str = TAVILY_URL,
        transport: httpx.BaseTransport | None = None,
    ):
        """``transport`` is for tests: pass an ``httpx.MockTransport`` to avoid network calls."""
        self._api_key = api_key.strip()
        self._url = url
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if not self.is_configured():
            raise SearchUnavailable(UnavailableReason.NOT_CONFIGURED)

        payload: dict[str, Any] = {
            "query": request.query,
            "search_depth": "basic",
            "max_results": min(request.max_results, TAVILY_MAX_RESULTS),
            "include_raw_content": "text",
            "include_answer": False,
            "include_images": False,
            "include_domains": list(request.include_domains),
        }
        if request.include_domains:
            # Make the domain list a hard filter (this is also the API default).
            payload["include_domains_mode"] = "restrict"

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=request.timeout_s, transport=self._transport) as client:
                response = client.post(
                    self._url,
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
        except httpx.TimeoutException:
            self._log("timeout", started)
            raise SearchUnavailable(UnavailableReason.TIMEOUT) from None
        except httpx.HTTPError:
            self._log("connection_error", started)
            raise SearchUnavailable(UnavailableReason.CONNECTION_ERROR) from None

        status = response.status_code
        self._log(status, started)
        if status != 200:
            raise SearchUnavailable(_reason_for_status(status))
        try:
            body = response.json()
        except ValueError:
            raise SearchUnavailable(UnavailableReason.BAD_RESPONSE) from None
        return _parse_hits(body)

    def _log(self, status: int | str, started: float) -> None:
        # Only the provider, the status, and the latency are logged: never the query.
        logger.info(
            "web search provider=%s status=%s latency_ms=%d",
            self.name,
            status,
            round((time.perf_counter() - started) * 1000),
        )
