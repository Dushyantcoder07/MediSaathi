# LLM provider adapters

Only the `llm_gateway` package imports from this folder. Extraction, lookup, and translation code
call `app.llm_gateway.get_gateway()` and never name a vendor.

The gateway talks to a provider through the `LLMProvider` interface (`app/llm_gateway/base.py`).
The provider is chosen by the `LLM_PROVIDER` environment variable.

## Built in

`openai_compatible.py` is one adapter for every server that offers the OpenAI chat-completions API.
`openai`, `groq`, `gemini`, and `openai_compatible` are presets of it (`app/llm_gateway/presets.py`).
A preset holds a default base URL, the JSON modes the provider supports, and the names of its
settings (`<NAME>_API_KEY`, `<NAME>_MODEL`). Model names are never written in code.

`LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` override the preset values. A server without a key
(for example a local model server) works with `LLM_PROVIDER=openai_compatible`; the hosted presets
need a key.

## Add a provider with an OpenAI-style endpoint

1. Add a `Preset` to `PRESETS` in `app/llm_gateway/presets.py` (name, base URL, capabilities,
   and the setting names for its key and model).
2. Add the settings to `app/config.py` and `backend/.env.example`. Keep the test that compares
   them in sync.
3. Set `LLM_PROVIDER=<name>`. No other code changes.

The built-in registration loop in `providers/__init__.py` registers every entry of `PRESETS`.

## Add a provider with its own API (for example a native Anthropic adapter)

1. Create `providers/<vendor>.py` with a class that implements `LLMProvider`:
   - `name`, `model`, and `capabilities` (a `ProviderCapabilities`).
   - `is_configured()` returns True when the key and model are present.
   - `complete(request, json_mode)` makes one call and returns an `LLMResponse` (raw text, model,
     token counts when known, latency).
2. Map every vendor error to the gateway errors in `app/llm_gateway/types.py`, so callers never see
   vendor error shapes:
   - 401 or 403: `LLMAuthError`
   - 429: `LLMRateLimited(message, retry_after)`
   - network failure, timeout, 5xx, or an unusable answer: `LLMUnavailable`
   - the vendor rejected the requested JSON mode: `LLMModeRejected` (the gateway then retries once
     with a weaker mode and remembers it)
   Error messages must not contain prompts or answers.
3. Register it by name, for example in `providers/__init__.py`:
   `registry.register("anthropic", lambda settings: AnthropicProvider.from_settings(settings))`.
4. Add a provider contract test in `tests/unit/` (use `httpx.MockTransport`; no real network calls).

Do not log prompts or answers. The gateway logs the purpose, provider, model, status, latency, and
token counts for every call.
