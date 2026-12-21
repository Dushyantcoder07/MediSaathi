"""Provider-neutral request, result, and error types for web search."""

from dataclasses import dataclass
from enum import StrEnum


class UnavailableReason(StrEnum):
    """Short reason codes carried by SearchUnavailable. They never contain vendor details."""

    NOT_CONFIGURED = "not_configured"  # lookup disabled, provider not registered, or key missing
    TIMEOUT = "timeout"
    CONNECTION_ERROR = "connection_error"
    AUTH_FAILED = "auth_failed"  # HTTP 401 or 403
    RATE_LIMITED = "rate_limited"  # HTTP 429 or a plan or usage limit
    SERVER_ERROR = "server_error"  # HTTP 5xx
    REQUEST_REJECTED = "request_rejected"  # any other HTTP error status
    BAD_RESPONSE = "bad_response"  # 200 with a body that is not a usable result list


class SearchUnavailable(Exception):
    """The single error callers handle when a web search cannot be completed."""

    def __init__(self, reason: UnavailableReason | str):
        super().__init__(str(reason))
        self.reason = reason


@dataclass(frozen=True)
class SearchRequest:
    """What is sent to a search provider.

    ``include_domains`` is passed to the provider exactly as given. The caller is still
    responsible for checking the returned hosts against its own allow-list.
    """

    query: str
    include_domains: tuple[str, ...] = ()
    max_results: int = 5
    timeout_s: float = 30.0

    def __post_init__(self) -> None:
        # Accept any iterable of strings (for example a list) and keep the order unchanged.
        object.__setattr__(self, "include_domains", tuple(self.include_domains))
        if self.max_results < 1:
            raise ValueError("max_results must be at least 1")
        if self.timeout_s <= 0:
            raise ValueError("timeout_s must be greater than 0")


@dataclass(frozen=True)
class SearchHit:
    """One search result with the page text the provider returned for it."""

    url: str
    title: str
    text: str
