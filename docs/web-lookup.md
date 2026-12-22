# Web Lookup

Web lookup is optional. It finds product details only: brand name, manufacturer, strength, dosage form, and active ingredients. It never supplies dose quantity, frequency, meal relation, duration, or safety rules.

## Setup

```bash
WEB_LOOKUP_ENABLED=true
SEARCH_PROVIDER=tavily
SEARCH_API_KEY=your-key
SEARCH_TIMEOUT_SECONDS=30
TRUSTED_SOURCES_FILE=app/data/trusted_sources.json
LOOKUP_CACHE_TTL_DAYS=7
```

Tavily is the built-in adapter. Bing Search API was retired on 11 August 2025 and is not used.

## Consent and privacy

Before the first online lookup, the user must acknowledge a notice in the browser. The backend also requires `web_consent_at` on the profile (`POST /profiles/{id}/consents` with `{"kind":"web"}`).

The search request contains only:

- medicine name,
- manufacturer,
- dosage form.

The search provider never receives the patient name, profile, prescription image, dose, frequency, meal relation, duration, or other health data.

For each trusted result, the LLM receives only the retrieved page text and the requested medicine name. No profile fields are sent.

## Trusted sources

`TRUSTED_SOURCES_FILE` is a JSON list:

```json
[
  {"domain": "nhs.uk", "tier": "official", "note": "UK National Health Service"},
  {"domain": "1mg.com", "tier": "pharmacy_listing", "note": "Online pharmacy"}
]
```

Tiers are `official` or `pharmacy_listing`. The starter file is a proposal for the project owner to review. Domains are enforced twice: `include_domains` is sent to the provider, and every returned URL is checked again. Subdomains of a listed domain are accepted.

## How suggestions are built

1. The request is built from the three allowed fields.
2. The cache is checked using a hash of those fields and `LOOKUP_CACHE_TTL_DAYS`.
3. The Search Gateway calls the provider with the allow-list and a timeout.
4. Untrusted hosts are dropped.
5. For each remaining page, the LLM extracts product details using a schema with no regimen fields.
6. Every value must be found in the page text. Ungrounded values are removed; the LLM cannot fill them from memory.
7. A suggestion needs at least one grounded active ingredient. Equal suggestions from several pages are merged and list all source URLs.

The suggestion stores source URL, supporting snippet, source tier, retrieval date, and match score. Nothing is applied until the user selects and confirms it. Applying a suggestion never writes to the knowledge base.

## Failure behaviour

If web lookup is disabled, not configured, missing consent, times out, or the search/LLM call fails, the API returns a plain unavailable error. The UI offers pack scan and manual entry. The OCR text and the user's work are kept.

A transient LLM failure (timeout or 5xx) is retried once for each page. If the provider is still unavailable, the lookup fails.

### Troubleshooting "Online lookup is unavailable"

1. Start Docker with `make docker-up`, not plain `docker compose up`. The Makefile passes `backend/.env` to Compose; a plain Compose command does not read that file and starts with web lookup and the LLM switched off.
2. Check `GET /api/v1/health`: `web_lookup_configured` and `llm_configured` must both be `true`.
3. Acknowledge the online lookup notice for the current profile. Consent is stored per profile, not only in the browser.
4. Check the backend logs for `purpose=web_details` and `status=unavailable`. A transient provider error is retried once; a rejected key or unregistered provider needs a configuration fix.
5. If only some pages fail, the lookup still fails by design. Retry after the provider recovers.