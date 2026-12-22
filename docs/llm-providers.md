# LLM Providers

All LLM calls go through `app/llm_gateway`. Callers never name a vendor. The active provider is selected with `LLM_PROVIDER`.

## Built-in providers

| Name | Default base URL | Key/model variables |
| --- | --- | --- |
| `openai` | `https://api.openai.com/v1` | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| `groq` | `https://api.groq.com/openai/v1` | `GROQ_API_KEY`, `GROQ_MODEL` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| `openai_compatible` | `LLM_BASE_URL` | `LLM_API_KEY`, `LLM_MODEL` |

`LLM_API_KEY` and `LLM_MODEL`, when set, override the provider-specific values. `LLM_BASE_URL` overrides the preset base URL, so a local model server or router can be used. Model names are never hard-coded.

Example for Groq:

```bash
LLM_PROVIDER=groq
GROQ_API_KEY=your-key
GROQ_MODEL=your-model-name
```

Example for a custom OpenAI-compatible server:

```bash
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=http://localhost:8080/v1
LLM_API_KEY=local-key
LLM_MODEL=local-model
```

## JSON output mode

`LLM_JSON_MODE` defaults to `auto`:

1. Use strict `json_schema` when the request has a schema and the provider declares support.
2. Otherwise use `json_object` when supported, with schema text added to the prompt.
3. Otherwise use `prompt` mode.

If a provider rejects a mode with an HTTP 400 that mentions `response_format`, the gateway retries once with the next weaker mode and remembers that ceiling for the process. Schema validation still runs after every answer.

## Errors and privacy

The gateway maps vendor errors to `LLMNotConfigured`, `LLMAuthError`, `LLMRateLimited`, `LLMUnavailable`, and `LLMInvalidJson`. Callers offer manual entry when AI is unavailable.

Logs contain only purpose, provider, model, mode, status, latency, and token counts. Prompts and responses are never logged. The Authorization header is sent only to the configured base URL.

## Add an OpenAI-compatible provider

1. Add a `Preset` in `app/llm_gateway/presets.py` with a name, base URL, capabilities, and the settings attributes for its key and model.
2. Add the two environment variable names to `backend/.env.example` and `Settings` in `app/config.py`.
3. Register it through `PRESETS`; the existing `openai_compatible` adapter is reused.

## Add a native provider adapter

1. Create a class in `app/llm_gateway/providers/` that implements `LLMProvider`: `name`, `model`, `capabilities`, `is_configured()`, and `complete(request, json_mode)` returning `LLMResponse`.
2. Map vendor failures to the gateway error types.
3. Register a factory with `registry.register(name, factory)`. See `app/llm_gateway/providers/README.md`.
4. Do not change extraction, lookup, or vernacular callers.

Test with `httpx.MockTransport`: request URL, auth header, model, messages, JSON mode, response parsing, and error mapping for 401, 429, 5xx, timeout, and mode rejection.