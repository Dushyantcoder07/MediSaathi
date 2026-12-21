"""Tests for the search gateway: Tavily request shape, parsing, error mapping, registry, logs.

No test makes a real network call: every HTTP request goes to an httpx.MockTransport.
"""

import json
import logging

import httpx
import pytest

from app.config import Settings
from app.search_gateway import (
    SearchHit,
    SearchProvider,
    SearchRequest,
    SearchUnavailable,
    UnavailableReason,
    get_search_gateway,
    registry,
)
from app.search_gateway.gateway import SearchGateway
from app.search_gateway.providers.tavily import TAVILY_URL, TavilyProvider

API_KEY = "tvly-test-secret-key"
QUERY = "Zorvexa 500 Acme Pharma tablet"
DOMAINS = ("zeta.example.org", "alpha.example.com", "beta.example.net")


class Recorder:
    """A MockTransport handler that records requests and answers with a fixed response."""

    def __init__(self, status=200, body=None, raw=None, error=None):
        self.requests: list[httpx.Request] = []
        self._status, self._body, self._raw, self._error = status, body, raw, error

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        if self._raw is not None:
            return httpx.Response(self._status, content=self._raw)
        return httpx.Response(self._status, json=self._body if self._body is not None else {"results": []})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def make_provider(recorder: Recorder, key: str = API_KEY) -> TavilyProvider:
    return TavilyProvider(key, transport=recorder.transport)


def make_request(**overrides) -> SearchRequest:
    values = {"query": QUERY, "include_domains": DOMAINS, "max_results": 3, "timeout_s": 12.0}
    values.update(overrides)
    return SearchRequest(**values)


# --- request shape -------------------------------------------------------------------


def test_request_shape():
    recorder = Recorder()
    make_provider(recorder).search(make_request())

    (sent,) = recorder.requests
    assert sent.method == "POST"
    assert str(sent.url) == TAVILY_URL == "https://api.tavily.com/search"
    assert sent.headers["Authorization"] == f"Bearer {API_KEY}"
    body = json.loads(sent.content)
    assert body["query"] == QUERY
    assert body["max_results"] == 3
    assert body["include_raw_content"] == "text"
    assert body["include_answer"] is False
    assert body["include_domains_mode"] == "restrict"


def test_include_domains_are_passed_exactly_and_in_order():
    recorder = Recorder()
    make_provider(recorder).search(make_request(include_domains=list(DOMAINS)))

    body = json.loads(recorder.requests[0].content)
    assert body["include_domains"] == list(DOMAINS)


def test_empty_include_domains_sends_an_empty_list_without_a_mode():
    recorder = Recorder()
    make_provider(recorder).search(make_request(include_domains=()))

    body = json.loads(recorder.requests[0].content)
    assert body["include_domains"] == []
    assert "include_domains_mode" not in body


def test_max_results_is_limited_to_what_tavily_accepts():
    recorder = Recorder()
    make_provider(recorder).search(make_request(max_results=500))

    assert json.loads(recorder.requests[0].content)["max_results"] == 20


def test_invalid_request_values_are_rejected():
    with pytest.raises(ValueError):
        SearchRequest(query="x", max_results=0)
    with pytest.raises(ValueError):
        SearchRequest(query="x", timeout_s=0)


# --- parsing -------------------------------------------------------------------------


def test_hits_are_parsed_with_page_text():
    body = {
        "results": [
            {
                "url": "https://alpha.example.com/zorvexa",
                "title": "Zorvexa 500",
                "content": "short extract",
                "raw_content": "  Full page text about Zorvexa 500 mg.  ",
                "score": 0.9,
            },
            {"url": "https://beta.example.net/z", "title": "Z", "content": "only an extract"},
        ]
    }
    hits = make_provider(Recorder(body=body)).search(make_request())

    assert hits == [
        SearchHit("https://alpha.example.com/zorvexa", "Zorvexa 500", "Full page text about Zorvexa 500 mg."),
        SearchHit("https://beta.example.net/z", "Z", "only an extract"),
    ]


def test_adapter_does_not_filter_domains():
    body = {"results": [{"url": "https://not-trusted.example/page", "title": "t", "content": "text"}]}
    hits = make_provider(Recorder(body=body)).search(make_request())

    assert [h.url for h in hits] == ["https://not-trusted.example/page"]


def test_results_without_url_or_text_are_skipped():
    body = {
        "results": [
            "not a dict",
            {"title": "no url", "content": "text"},
            {"url": "https://alpha.example.com/a", "title": "no text", "content": "  ", "raw_content": None},
            {"url": "https://alpha.example.com/b", "content": "kept"},
        ]
    }
    hits = make_provider(Recorder(body=body)).search(make_request())

    assert hits == [SearchHit("https://alpha.example.com/b", "", "kept")]


def test_no_results_gives_an_empty_list():
    assert make_provider(Recorder(body={"results": []})).search(make_request()) == []


# --- error mapping -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (401, UnavailableReason.AUTH_FAILED),
        (403, UnavailableReason.AUTH_FAILED),
        (429, UnavailableReason.RATE_LIMITED),
        (432, UnavailableReason.RATE_LIMITED),
        (433, UnavailableReason.RATE_LIMITED),
        (500, UnavailableReason.SERVER_ERROR),
        (502, UnavailableReason.SERVER_ERROR),
        (503, UnavailableReason.SERVER_ERROR),
        (400, UnavailableReason.REQUEST_REJECTED),
        (422, UnavailableReason.REQUEST_REJECTED),
    ],
)
def test_http_error_statuses_map_to_search_unavailable(status, reason):
    recorder = Recorder(status=status, body={"detail": {"error": "vendor specific text"}})
    with pytest.raises(SearchUnavailable) as caught:
        make_provider(recorder).search(make_request())

    assert caught.value.reason == reason
    assert "vendor specific text" not in str(caught.value)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (httpx.ReadTimeout("slow"), UnavailableReason.TIMEOUT),
        (httpx.ConnectTimeout("slow"), UnavailableReason.TIMEOUT),
        (httpx.ConnectError("no route"), UnavailableReason.CONNECTION_ERROR),
        (httpx.ReadError("reset"), UnavailableReason.CONNECTION_ERROR),
    ],
)
def test_network_failures_map_to_search_unavailable(error, reason):
    with pytest.raises(SearchUnavailable) as caught:
        make_provider(Recorder(error=error)).search(make_request())

    assert caught.value.reason == reason


@pytest.mark.parametrize(
    "recorder",
    [
        Recorder(raw=b"<html>not json</html>"),
        Recorder(raw=b""),
        Recorder(body=["a", "list"]),
        Recorder(body={"answer": "no results key"}),
        Recorder(body={"results": "not a list"}),
        Recorder(body={"results": None}),
    ],
    ids=["html", "empty", "list-body", "no-results-key", "results-string", "results-null"],
)
def test_malformed_responses_map_to_search_unavailable(recorder):
    with pytest.raises(SearchUnavailable) as caught:
        make_provider(recorder).search(make_request())

    assert caught.value.reason == UnavailableReason.BAD_RESPONSE


# --- not configured ------------------------------------------------------------------


def test_provider_without_key_is_not_configured_and_sends_nothing():
    recorder = Recorder()
    provider = make_provider(recorder, key="  ")

    assert provider.is_configured() is False
    with pytest.raises(SearchUnavailable) as caught:
        provider.search(make_request())
    assert caught.value.reason == UnavailableReason.NOT_CONFIGURED
    assert recorder.requests == []


def gateway_for(**settings_values) -> SearchGateway:
    return get_search_gateway(Settings(**settings_values))


@pytest.mark.parametrize(
    "settings_values",
    [
        {"web_lookup_enabled": False, "search_provider": "tavily", "search_api_key": API_KEY},
        {"web_lookup_enabled": True, "search_provider": "tavily", "search_api_key": ""},
        {"web_lookup_enabled": True, "search_provider": "no-such-provider", "search_api_key": API_KEY},
        {"web_lookup_enabled": True, "search_provider": "", "search_api_key": API_KEY},
    ],
    ids=["disabled", "missing-key", "unknown-provider", "empty-provider"],
)
def test_gateway_not_configured_cases(settings_values):
    gateway = gateway_for(**settings_values)

    assert gateway.is_configured() is False
    with pytest.raises(SearchUnavailable) as caught:
        gateway.search(make_request())
    assert caught.value.reason == UnavailableReason.NOT_CONFIGURED


def test_gateway_is_configured_when_enabled_registered_and_keyed():
    gateway = gateway_for(
        web_lookup_enabled=True, search_provider="Tavily", search_api_key=API_KEY, search_timeout_seconds=25
    )

    assert gateway.is_configured() is True
    assert gateway.provider_name == "tavily"
    assert gateway.default_timeout_s == 25.0


def test_gateway_passes_the_request_to_the_provider():
    recorder = Recorder(body={"results": [{"url": "https://alpha.example.com/a", "content": "text"}]})
    gateway = SearchGateway(make_provider(recorder), enabled=True)

    hits = gateway.search(make_request())

    assert [h.url for h in hits] == ["https://alpha.example.com/a"]
    assert len(recorder.requests) == 1


def test_disabled_gateway_does_not_call_the_provider():
    recorder = Recorder()
    gateway = SearchGateway(make_provider(recorder), enabled=False)

    with pytest.raises(SearchUnavailable):
        gateway.search(make_request())
    assert recorder.requests == []


# --- registry ------------------------------------------------------------------------


@pytest.fixture
def clean_registry():
    before = dict(registry._factories)
    yield
    registry._factories.clear()
    registry._factories.update(before)


def test_tavily_is_registered_by_default():
    assert "tavily" in registry.registered_names()


def test_unknown_provider_name_returns_none_and_logs_registered_names(caplog):
    with caplog.at_level(logging.WARNING):
        assert registry.create("nope", Settings()) is None

    assert "tavily" in caplog.text


def test_custom_provider_can_be_registered_and_selected(clean_registry):
    class FakeProvider(SearchProvider):
        name = "fake"

        def is_configured(self) -> bool:
            return True

        def search(self, request: SearchRequest) -> list[SearchHit]:
            return [SearchHit("https://alpha.example.com/f", "F", request.query)]

    registry.register("Fake", lambda settings: FakeProvider())

    assert "fake" in registry.registered_names()
    gateway = gateway_for(web_lookup_enabled=True, search_provider="fake")
    assert gateway.search(make_request())[0].text == QUERY


# --- logging -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "recorder",
    [
        Recorder(body={"results": [{"url": "https://alpha.example.com/a", "content": QUERY}]}),
        Recorder(status=429),
        Recorder(error=httpx.ReadTimeout(f"timed out while searching {QUERY}")),
    ],
    ids=["success", "http-error", "timeout"],
)
def test_logs_never_contain_the_query_or_the_key(recorder, caplog):
    with caplog.at_level(logging.DEBUG):
        try:
            make_provider(recorder).search(make_request())
        except SearchUnavailable:
            pass

    assert "provider=tavily" in caplog.text
    assert "latency_ms=" in caplog.text
    for secret in (QUERY, "Zorvexa", "Acme", API_KEY):
        assert secret not in caplog.text
    for domain in DOMAINS:
        assert domain not in caplog.text
