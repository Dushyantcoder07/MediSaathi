"""Tests for the LLM gateway: request shape, JSON modes, error mapping, downgrade, selection, logs.

No real network calls: every HTTP exchange goes through httpx.MockTransport.
"""

import json
import logging

import httpx
import pytest

from app.config import Settings
from app.llm_gateway import (
    JsonMode,
    LLMAuthError,
    LLMGateway,
    LLMInvalidJson,
    LLMNotConfigured,
    LLMProvider,
    LLMRateLimited,
    LLMRequest,
    LLMResponse,
    LLMUnavailable,
    ProviderCapabilities,
    get_gateway,
    registered_names,
    registry,
)
from app.llm_gateway.gateway import choose_json_mode, reset_mode_memory
from app.llm_gateway.json_extract import extract_json
from app.llm_gateway.providers.openai_compatible import OpenAICompatibleProvider, build_provider

SCHEMA = {
    "type": "object",
    "properties": {"medicine_name": {"type": "string"}},
    "required": ["medicine_name"],
    "additionalProperties": False,
}
ANSWER = {"medicine_name": "Dolo 650"}
PROMPT_TEXT = "SECRET-PROMPT-Ramesh-Kumar-Dolo"
ANSWER_TEXT = json.dumps(ANSWER)
BUILTIN_NAMES = ["gemini", "groq", "openai", "openai_compatible"]

# name, settings, expected URL, key, model, JSON mode used by default
PRESET_CASES = [
    (
        "openai",
        dict(openai_api_key="oa-key", openai_model="oa-model"),
        "https://api.openai.com/v1/chat/completions",
        "oa-key",
        "oa-model",
        JsonMode.JSON_SCHEMA,
    ),
    (
        "groq",
        dict(groq_api_key="gq-key", groq_model="gq-model"),
        "https://api.groq.com/openai/v1/chat/completions",
        "gq-key",
        "gq-model",
        JsonMode.JSON_OBJECT,
    ),
    (
        "gemini",
        dict(gemini_api_key="gm-key", gemini_model="gm-model"),
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "gm-key",
        "gm-model",
        JsonMode.JSON_SCHEMA,
    ),
    (
        "openai_compatible",
        dict(llm_base_url="http://localhost:8080/v1/", llm_api_key="c-key", llm_model="c-model"),
        "http://localhost:8080/v1/chat/completions",
        "c-key",
        "c-model",
        JsonMode.JSON_OBJECT,
    ),
]


# -- helpers --------------------------------------------------------------------------


def ok(text=ANSWER_TEXT, model="served-model", prompt_tokens=11, completion_tokens=7):
    return httpx.Response(
        200,
        json={
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
        },
    )


def format_error(message="response_format json_schema is not supported by this model"):
    return httpx.Response(400, json={"error": {"message": message}})


class Script:
    """A scripted server. Items are returned in order; the last one repeats. Exceptions are raised."""

    def __init__(self, *items):
        self.items = list(items)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        item = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(item, Exception):
            raise item
        return item

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self))

    def body(self, index=-1):
        return json.loads(self.requests[index].content)


def make_request(**overrides):
    values = dict(purpose="extraction", system="Extract medicines.", user=PROMPT_TEXT, json_schema=SCHEMA)
    values.update(overrides)
    return LLMRequest(**values)


def make_gateway(script, name="openai", override=None, **settings_values):
    values = dict(PRESET_CASES[0][1]) if name == "openai" else {}
    values.update(settings_values)
    settings = Settings(llm_provider=name, **values)
    provider = build_provider(name, settings, client=script.client())
    return LLMGateway(provider, json_mode_override=override)


@pytest.fixture(autouse=True)
def clean_state():
    """Each test starts without remembered downgrades and leaves the registry as it found it."""
    reset_mode_memory()
    names_before = set(registered_names())
    yield
    for name in set(registered_names()) - names_before:
        registry.unregister(name)
    reset_mode_memory()


# -- request shape per preset and JSON mode --------------------------------------------


@pytest.mark.parametrize("name, values, url, key, model, mode", PRESET_CASES)
def test_request_shape_for_each_preset(name, values, url, key, model, mode):
    script = Script(ok())
    settings = Settings(llm_provider=name, **values)
    gateway = LLMGateway(build_provider(name, settings, client=script.client()))

    result = gateway.complete_json(make_request(max_output_tokens=900))

    request, body = script.requests[0], script.body()
    assert request.method == "POST"
    assert str(request.url) == url
    assert request.headers["authorization"] == f"Bearer {key}"
    assert body["model"] == model
    assert body["temperature"] == 0
    assert body["max_tokens"] == 900
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["messages"][1]["content"] == PROMPT_TEXT
    system = body["messages"][0]["content"]
    if mode is JsonMode.JSON_SCHEMA:
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {"name": "result", "schema": SCHEMA, "strict": True},
        }
        assert system == "Extract medicines."
    else:
        assert body["response_format"] == {"type": "json_object"}
        assert "Extract medicines." in system and "JSON" in system
        assert json.dumps(SCHEMA) in system
    assert result.mode is mode
    assert result.provider == name


@pytest.mark.parametrize(
    "mode, response_format, schema_in_system",
    [
        (JsonMode.JSON_SCHEMA, {"type": "json_schema"}, False),
        (JsonMode.JSON_OBJECT, {"type": "json_object"}, True),
        (JsonMode.PROMPT, None, True),
    ],
)
def test_each_json_mode_builds_its_own_request(mode, response_format, schema_in_system):
    script = Script(ok())
    gateway = make_gateway(script, override=mode)

    result = gateway.complete_json(make_request())

    body = script.body()
    if response_format is None:
        assert "response_format" not in body
    else:
        assert body["response_format"]["type"] == response_format["type"]
    system = body["messages"][0]["content"]
    assert (json.dumps(SCHEMA) in system) is schema_in_system
    if mode is not JsonMode.JSON_SCHEMA:
        assert "JSON" in system  # some providers insist on the word in json_object mode
    assert result.mode is mode


def test_request_without_schema_never_sends_a_strict_schema():
    script = Script(ok())
    gateway = make_gateway(script, override="json_schema")

    result = gateway.complete_json(make_request(json_schema=None))

    assert script.body()["response_format"] == {"type": "json_object"}
    assert "JSON" in script.body()["messages"][0]["content"]
    assert result.mode is JsonMode.JSON_OBJECT


def test_provider_specific_variables_and_overrides():
    values = dict(
        openai_api_key="oa-key", openai_model="oa-model", groq_api_key="gq-key", groq_model="gq-model"
    )
    # Only the selected provider's variables are used.
    script = Script(ok())
    make_gateway(script, name="groq", **values).complete_json(make_request())
    assert script.requests[0].headers["authorization"] == "Bearer gq-key"
    assert script.body()["model"] == "gq-model"

    # LLM_API_KEY, LLM_MODEL, and LLM_BASE_URL override the preset values.
    script = Script(ok())
    gateway = make_gateway(
        script,
        name="groq",
        llm_api_key="override-key",
        llm_model="override-model",
        llm_base_url="https://router.example/v1",
        **values,
    )
    gateway.complete_json(make_request())
    assert str(script.requests[0].url) == "https://router.example/v1/chat/completions"
    assert script.requests[0].headers["authorization"] == "Bearer override-key"
    assert script.body()["model"] == "override-model"


def test_system_message_is_merged_when_provider_has_no_system_role():
    script = Script(ok())
    provider = OpenAICompatibleProvider(
        "custom",
        "http://x.example/v1",
        "k",
        "m",
        ProviderCapabilities(json_object=True, system_role=False),
        client=script.client(),
    )
    LLMGateway(provider).complete_json(make_request())
    messages = script.body()["messages"]
    assert [m["role"] for m in messages] == ["user"]
    assert "Extract medicines." in messages[0]["content"] and PROMPT_TEXT in messages[0]["content"]


def test_request_timeout_overrides_the_default():
    script = Script(ok())
    gateway = make_gateway(script, llm_timeout_seconds=33)
    gateway.complete_json(make_request())
    assert script.requests[0].extensions["timeout"]["read"] == 33
    gateway.complete_json(make_request(timeout_s=5))
    assert script.requests[1].extensions["timeout"]["read"] == 5


# -- parsing --------------------------------------------------------------------------


def test_normal_response_is_parsed():
    gateway = make_gateway(Script(ok(model="gpt-served")))
    result = gateway.complete_json(make_request())
    assert result.data == ANSWER
    assert result.model == "gpt-served"
    assert result.provider == "openai"


@pytest.mark.parametrize(
    "wrapped",
    [
        f"```json\n{ANSWER_TEXT}\n```",
        f"```\n{ANSWER_TEXT}\n```",
        f"Sure! Here is the result:\n{ANSWER_TEXT}\nLet me know if you need more.",
        f"Note {{not json}} first. ```json\n{ANSWER_TEXT}\n```",
    ],
)
def test_fenced_or_prose_wrapped_json_is_extracted(wrapped):
    gateway = make_gateway(Script(ok(text=wrapped)))
    assert gateway.complete_json(make_request()).data == ANSWER


@pytest.mark.parametrize("text", ["", "I cannot help with that.", "[1, 2, 3]", '{"broken": '])
def test_answer_without_json_object_raises_invalid_json(text):
    gateway = make_gateway(Script(ok(text=text)))
    with pytest.raises(LLMInvalidJson):
        gateway.complete_json(make_request())


def test_null_content_raises_invalid_json():
    response = httpx.Response(200, json={"choices": [{"message": {"content": None}}]})
    with pytest.raises(LLMInvalidJson):
        make_gateway(Script(response)).complete_json(make_request())


def test_extract_json_handles_nesting_and_braces_in_strings():
    nested = {"a": {"b": [1, {"c": "}{"}]}, "d": "text with } brace"}
    assert extract_json(f"Result: ```json\n{json.dumps(nested)}\n``` done") == nested
    assert extract_json('{"a": 1} {"b": 2}') == {"a": 1}
    with pytest.raises(LLMInvalidJson):
        extract_json("no braces here")


# -- error mapping --------------------------------------------------------------------


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failures_map_to_auth_error(status):
    gateway = make_gateway(Script(httpx.Response(status, text=PROMPT_TEXT)))
    with pytest.raises(LLMAuthError) as error:
        gateway.complete_json(make_request())
    assert PROMPT_TEXT not in str(error.value)


def test_rate_limit_maps_with_retry_after():
    gateway = make_gateway(Script(httpx.Response(429, headers={"Retry-After": "7"})))
    with pytest.raises(LLMRateLimited) as error:
        gateway.complete_json(make_request())
    assert error.value.retry_after == 7.0

    gateway = make_gateway(Script(httpx.Response(429)))
    with pytest.raises(LLMRateLimited) as error:
        gateway.complete_json(make_request())
    assert error.value.retry_after is None


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(500, text=PROMPT_TEXT),
        httpx.Response(503),
        httpx.Response(404),
        httpx.Response(400, json={"error": {"message": "context length exceeded"}}),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, text="not json at all"),
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("refused"),
    ],
    ids=["500", "503", "404", "400-other", "empty-choices", "non-json-body", "timeout", "connect-error"],
)
def test_other_failures_map_to_unavailable_and_are_not_retried(failure):
    script = Script(failure)
    with pytest.raises(LLMUnavailable) as error:
        make_gateway(script).complete_json(make_request())
    assert len(script.requests) == 1
    assert PROMPT_TEXT not in str(error.value)


# -- single downgrade on 400 about response_format -------------------------------------


def test_response_format_rejection_downgrades_once_and_is_remembered():
    script = Script(format_error(), ok(), ok())
    gateway = make_gateway(script)

    first = gateway.complete_json(make_request())

    assert len(script.requests) == 2
    assert script.body(0)["response_format"]["type"] == "json_schema"
    assert script.body(1)["response_format"] == {"type": "json_object"}
    assert json.dumps(SCHEMA) in script.body(1)["messages"][0]["content"]  # schema moves into the prompt
    assert first.mode is JsonMode.JSON_OBJECT

    # The next call (even from a new gateway) starts with the weaker mode.
    second = make_gateway(script).complete_json(make_request())
    assert len(script.requests) == 3
    assert script.body(2)["response_format"] == {"type": "json_object"}
    assert second.mode is JsonMode.JSON_OBJECT


def test_downgrade_memory_is_per_provider_and_model():
    script = Script(format_error(), ok(), ok())
    make_gateway(script).complete_json(make_request())

    script = Script(ok())
    make_gateway(script, openai_model="another-model").complete_json(make_request())
    assert script.body()["response_format"]["type"] == "json_schema"


def test_json_object_rejection_downgrades_to_prompt_mode():
    script = Script(format_error("response_format json_object is not supported"), ok())
    result = make_gateway(script, name="groq", groq_api_key="k", groq_model="m").complete_json(make_request())

    assert len(script.requests) == 2
    assert "response_format" not in script.body(1)
    assert json.dumps(SCHEMA) in script.body(1)["messages"][0]["content"]
    assert result.mode is JsonMode.PROMPT


def test_only_one_downgrade_per_call_and_failure_is_not_remembered():
    script = Script(format_error(), format_error())
    gateway = make_gateway(script)
    with pytest.raises(LLMUnavailable):
        gateway.complete_json(make_request())
    assert len(script.requests) == 2  # schema, then object; no third attempt

    # Nothing was remembered, so the next call starts at the strongest mode again.
    script = Script(ok())
    make_gateway(script).complete_json(make_request())
    assert script.body()["response_format"]["type"] == "json_schema"


def test_rejection_in_prompt_mode_is_not_retried():
    script = Script(format_error())
    with pytest.raises(LLMUnavailable):
        make_gateway(script, override=JsonMode.PROMPT).complete_json(make_request())
    assert len(script.requests) == 1


def test_other_400_errors_do_not_trigger_a_downgrade():
    script = Script(httpx.Response(400, json={"error": {"message": "invalid model"}}), ok())
    with pytest.raises(LLMUnavailable):
        make_gateway(script).complete_json(make_request())
    assert len(script.requests) == 1


# -- selection and configuration ---------------------------------------------------------


def test_builtin_providers_are_registered_and_no_fake_provider_is_in_production():
    assert registered_names() == BUILTIN_NAMES


@pytest.mark.parametrize("name", ["", "no-such-vendor"])
def test_missing_or_unregistered_provider_is_not_configured_and_does_not_crash(name):
    gateway = get_gateway(Settings(llm_provider=name, openai_api_key="k", openai_model="m"))

    assert gateway.is_configured() is False
    with pytest.raises(LLMNotConfigured) as error:
        gateway.complete_json(make_request())
    if name:
        assert gateway.provider_name == name
        for registered in BUILTIN_NAMES:  # the message lists what is available
            assert registered in str(error.value)


@pytest.mark.parametrize(
    "values",
    [
        dict(groq_model="m"),  # key missing
        dict(groq_api_key="k"),  # model missing
    ],
    ids=["missing-key", "missing-model"],
)
def test_missing_key_or_model_means_not_configured_without_any_http_call(values):
    script = Script(ok())
    gateway = make_gateway(script, name="groq", **values)
    assert gateway.is_configured() is False
    with pytest.raises(LLMNotConfigured):
        gateway.complete_json(make_request())
    assert script.requests == []


def test_custom_server_needs_a_base_url_but_not_a_key():
    script = Script(ok())
    gateway = make_gateway(script, name="openai_compatible", llm_model="local-model")
    assert gateway.is_configured() is False  # no LLM_BASE_URL

    gateway = make_gateway(
        script, name="openai_compatible", llm_model="local-model", llm_base_url="http://localhost:11434/v1"
    )
    assert gateway.is_configured() is True
    gateway.complete_json(make_request())
    assert "authorization" not in script.requests[0].headers


def test_get_gateway_reads_the_selected_providers_variables():
    values = dict(openai_api_key="oa", openai_model="oa-model", groq_api_key="gq", groq_model="gq-model")
    gateway = get_gateway(Settings(llm_provider="Groq", **values))  # name is case-insensitive
    assert gateway.is_configured() is True
    assert gateway.provider_name == "groq"
    assert gateway.model == "gq-model"
    assert get_gateway(Settings(llm_provider="openai", **values)).model == "oa-model"


def test_registered_fake_provider_can_be_selected_by_name():
    class FakeProvider(LLMProvider):
        name = "fake"
        model = "fake-model"
        capabilities = ProviderCapabilities(json_object=True)

        def __init__(self):
            self.calls = []

        def is_configured(self):
            return True

        def complete(self, request, json_mode):
            self.calls.append((request, json_mode))
            return LLMResponse(text=f"```json\n{ANSWER_TEXT}\n```", model=self.model)

    fake = FakeProvider()
    registry.register("fake", lambda settings: fake)
    with pytest.raises(ValueError):
        registry.register("FAKE", lambda settings: fake)  # same name, different case
    assert "fake" in registered_names()

    result = get_gateway(Settings(llm_provider="fake")).complete_json(make_request())

    assert result.data == ANSWER and result.provider == "fake"
    assert fake.calls[0][1] is JsonMode.JSON_OBJECT
    assert fake.calls[0][0].user == PROMPT_TEXT


def test_llm_json_mode_setting_is_applied_through_get_gateway(caplog):
    script = Script(ok(), ok())
    registry.register("t-openai", lambda s: build_provider("openai", s, client=script.client()))
    values = PRESET_CASES[0][1]

    get_gateway(Settings(llm_provider="t-openai", llm_json_mode="prompt", **values)).complete_json(make_request())
    assert "response_format" not in script.body(0)

    with caplog.at_level(logging.WARNING, logger="app.llm_gateway"):
        gateway = get_gateway(Settings(llm_provider="t-openai", llm_json_mode="strict-please", **values))
    gateway.complete_json(make_request())
    assert script.body(1)["response_format"]["type"] == "json_schema"  # unknown value means auto
    assert "LLM_JSON_MODE" in caplog.text


# -- choose_json_mode -------------------------------------------------------------------

BOTH = ProviderCapabilities(json_schema=True, json_object=True)
OBJECT_ONLY = ProviderCapabilities(json_object=True)
SCHEMA_ONLY = ProviderCapabilities(json_schema=True)
NEITHER = ProviderCapabilities()


@pytest.mark.parametrize(
    "caps, override, has_schema, expected",
    [
        (BOTH, None, True, JsonMode.JSON_SCHEMA),
        (BOTH, "auto", True, JsonMode.JSON_SCHEMA),
        (BOTH, "unknown-value", True, JsonMode.JSON_SCHEMA),
        (BOTH, None, False, JsonMode.JSON_OBJECT),
        (OBJECT_ONLY, None, True, JsonMode.JSON_OBJECT),
        (SCHEMA_ONLY, None, True, JsonMode.JSON_SCHEMA),
        (SCHEMA_ONLY, None, False, JsonMode.PROMPT),
        (NEITHER, None, True, JsonMode.PROMPT),
        (NEITHER, None, False, JsonMode.PROMPT),
        (BOTH, "prompt", True, JsonMode.PROMPT),
        (BOTH, "json_object", True, JsonMode.JSON_OBJECT),
        (NEITHER, "json_schema", True, JsonMode.JSON_SCHEMA),  # an explicit override always wins
        (OBJECT_ONLY, JsonMode.JSON_SCHEMA, False, JsonMode.JSON_SCHEMA),
    ],
)
def test_choose_json_mode(caps, override, has_schema, expected):
    assert choose_json_mode(caps, override, has_schema) is expected


# -- logging ----------------------------------------------------------------------------


def test_logs_contain_metadata_but_never_prompts_answers_or_keys(caplog):
    api_key = "oa-key"
    gateway = make_gateway(Script(ok(text=f"```json\n{ANSWER_TEXT}\n```")))
    with caplog.at_level(logging.INFO, logger="app.llm_gateway"):
        gateway.complete_json(make_request(user=PROMPT_TEXT))

    text = caplog.text
    for expected in (
        "purpose=extraction",
        "provider=openai",
        "model=served-model",
        "mode=json_schema",
        "status=ok",
        "latency_ms=",
        "prompt_tokens=11",
        "completion_tokens=7",
    ):
        assert expected in text
    for secret in (PROMPT_TEXT, "Ramesh", "Dolo", "medicine_name", api_key, "Extract medicines."):
        assert secret not in text


@pytest.mark.parametrize(
    "response, status",
    [
        (httpx.Response(401, text=PROMPT_TEXT), "auth_error"),
        (httpx.Response(429, text=PROMPT_TEXT), "rate_limited"),
        (httpx.Response(500, text=PROMPT_TEXT), "unavailable"),
        (ok(text=f"{PROMPT_TEXT} but no json"), "invalid_json"),
    ],
)
def test_failures_are_logged_without_content(caplog, response, status):
    gateway = make_gateway(Script(response))
    with caplog.at_level(logging.INFO, logger="app.llm_gateway"):
        with pytest.raises(Exception):
            gateway.complete_json(make_request())

    assert f"status={status}" in caplog.text
    assert "provider=openai" in caplog.text
    assert PROMPT_TEXT not in caplog.text
    assert "oa-key" not in caplog.text
