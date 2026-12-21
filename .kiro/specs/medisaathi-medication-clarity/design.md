# Design Document: MediSaathi – Smart Medication Clarity Assistant

## Overview

MediSaathi turns several prescriptions from different doctors into one understandable, safety-checked daily routine in English, Hindi, or Marwari. The design follows one rule everywhere: **AI reads and explains, rules decide, and the person confirms.**

- The OCR_Engine and the LLM only read text and structure it. Every extracted value is grounded in the source text or marked uncertain.
- The Safety_Engine, Scheduler, and dose-status logic are deterministic Python functions with no LLM, no network, and no database access. They are easy to test with property-based tests.
- Prescriptions often list only a medicine name, company, and timing. Missing product details (strength, ingredients, form) come from the Medicine_Knowledge_Base, a pack photo, or an optional online lookup restricted to trusted sources. Each suggestion shows its source and needs User confirmation. No source can fill dose, frequency, meal relation, or duration.
- Safety rules come only from the versioned, labelled Demonstration_Dataset. Web results never create rules.

### Key Design Decisions

| # | Decision | Choice | Rationale |
|---|----------|--------|-----------|
| D1 | Safety logic | Pure functions over immutable input objects (functional core) | Deterministic, no LLM, property-testable (Req 15.1, 15.2) |
| D2 | Where product details come from | Three confirmed-by-user sources: knowledge base, pack photo, web lookup; each stored with Field_Provenance | Prescriptions rarely carry strength or composition (Req 8, 9) |
| D3 | Regimen details | Only from the prescription or the User. A deterministic regimen parser turns text into structured values | The LLM never decides doses (Req 8.9, 9.5) |
| D4 | Grounding | Every LLM-extracted value must be found in the source text by approximate matching, otherwise it is emptied or marked uncertain | Prevents invented values (Req 4.5, 4.6, 8.7, 8.8) |
| D5 | LLM access | A provider-neutral `LLM_Gateway` package with a provider registry. Callers never name a vendor. OpenAI, Groq, Gemini, and any OpenAI-compatible server are presets of one adapter; a native adapter (for example Anthropic) can be added as a new class and registered by name | Switching provider is a configuration change; adding a provider is one new adapter (Req 29.8 to 29.12, 27.1) |
| D6 | Web search | A `Search_Gateway` package with the same registry pattern. The Tavily adapter comes first because it supports restricting results to a domain list. Bing Search API was retired on 11 August 2025, so it is not an option | Domain allow-list is enforced twice: in the request and on the results (Req 8.6, 29.8) |
| D7 | OCR | Tesseract through `pytesseract`; PyMuPDF for PDF text layers and page rendering | PyMuPDF needs no extra system tools on Windows. Tesseract needs the `hin` language pack for Hindi text |
| D8 | Time handling | All schedule math uses minutes relative to the wake-up time, so sleep times after midnight need no special case | Removes a common class of midnight bugs (Req 1.5, 19.2, 20.1) |
| D9 | Reminders | Browser polling plus Notification API; the server decides Missed status | Matches the MVP limit that reminders work only while the app is open (Req 22.11) |
| D10 | Frontend language | JavaScript (JSX), React Router, TanStack Query, small in-house i18n helper | Fast for a one-day build; i18n helper makes the English fallback testable (Req 18.4) |
| D11 | Database setup | `create_all` on startup, no migration tool | Acceptable for an MVP with SQLite |
| D12 | Authentication | None. Local single-machine use; profiles are separate data sets | Out of scope for the MVP, stated in the requirements |

Sources checked while designing: [Tavily Search API reference](https://docs.tavily.com/documentation/api-reference/endpoint/search) and [Tavily credits and pricing](https://docs.tavily.com/documentation/api-credits) for the domain restriction and free tier, and a [report on the Bing Search API retirement](https://dev.to/cloro/what-replaced-the-bing-search-api-after-microsoft-retired-it-2l98). Content was rephrased for compliance with licensing restrictions.

## Architecture

### System Context

```mermaid
flowchart LR
    U[User: Patient or Caregiver] --> FE[Frontend_App<br/>React + Vite + Tailwind]
    FE -- REST JSON /api/v1 --> API[Backend_API<br/>FastAPI]
    API --> DB[(SQLite)]
    API --> FS[(Upload storage<br/>outside public folders)]
    API --> OCR[OCR engine interface<br/>Tesseract + PyMuPDF]
    API --> LGW[LLM_Gateway<br/>provider registry]
    LGW -- text only --> LLM[LLM provider chosen by LLM_PROVIDER<br/>OpenAI, Groq, Gemini, other compatible server]
    API --> SGW[Search_Gateway<br/>provider registry]
    SGW -- name, manufacturer, form only --> SRCH[Web search provider<br/>Tavily adapter first]
    API --> KB[(Medicine_Knowledge_Base<br/>seeded from JSON files)]
```

### Layering and Module Boundaries

The Backend_API has three layers. Imports only point downward.

1. **API layer** (`app/api`): FastAPI routers, request parsing, error mapping. No business logic.
2. **Service layer** (`app/<module>/service.py`): orchestration, transactions, calls to integrations and repositories.
3. **Core layer** (`app/<module>/core.py`): pure functions and immutable data classes. The Safety_Engine, Scheduler, Vernacular_Assistant renderer, regimen parser, resolver matching, and dose-status logic live here.

| Package | Responsibility | May import | Must not import |
|---------|----------------|------------|-----------------|
| `app/regimen` | Parse frequency, dose quantity, duration, and meal relation text into structured values | standard library | integrations, database |
| `app/safety` | Safety_Engine core and service | `app/regimen`, `app/knowledge` data classes | `app/extraction`, `app/lookup`, `app/llm_gateway`, `app/search_gateway` |
| `app/scheduling` | Scheduler core and service | `app/regimen`, `app/knowledge` data classes | `app/extraction`, `app/lookup`, `app/llm_gateway`, `app/search_gateway` |
| `app/vernacular` | Phrase rendering; translation of free text | `app/llm_gateway` (public API only), phrase files | `app/safety` internals |
| `app/extraction` | Prescription and pack text to structured items | `app/llm_gateway` (public API only), `app/regimen` | `app/safety`, any file under `app/llm_gateway/providers` |
| `app/lookup` | Knowledge base search and web lookup | `app/search_gateway` and `app/llm_gateway` (public APIs only), `app/knowledge` | `app/safety`, any provider adapter module |
| `app/ocr` | Text extraction from images and PDFs behind the `OcrEngine` interface | PyMuPDF, Pillow, pytesseract | `app/llm_gateway`, `app/search_gateway` |
| `app/resolver` | Name normalisation, knowledge base linking, ingredient canonicalisation | `app/knowledge` | `app/llm_gateway`, `app/search_gateway` |
| `app/reminders` | Dose events, status changes, missed-dose rule | `app/scheduling` data classes | `app/llm_gateway`, `app/search_gateway` |
| `app/llm_gateway` | Provider-neutral LLM access, provider registry, JSON handling, provider adapters | `httpx`, standard library | all other app packages |
| `app/search_gateway` | Provider-neutral web search access, provider registry, adapters | `httpx`, standard library | all other app packages |

Automated import tests enforce the "must not import" column. The first test covers `app/safety` and `app/scheduling` (Requirement 29.5). The second test checks that only `app/llm_gateway`, `app/search_gateway`, and `app/ocr` import HTTP clients or provider libraries for those purposes, and that no module outside `app/llm_gateway/providers` imports a provider adapter (Requirement 29.8).

### From Prescription to Routine

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend_App
    participant API as Backend_API
    participant OCR as OCR_Engine
    participant LLM as LLM_Gateway and provider
    participant KB as Knowledge Base
    U->>FE: Upload prescriptions (several files)
    FE->>API: POST multipart files
    API->>API: Validate signature, size, pages
    API-->>FE: Per-file accepted or rejected
    API->>OCR: Extract text (background task)
    OCR-->>API: OCR_Text per page
    API->>LLM: OCR_Text only
    LLM-->>API: JSON items
    API->>API: Validate schema, ground values, parse regimen
    FE->>API: Poll status
    API-->>FE: Items with uncertain fields
    U->>FE: Find details (name, company only)
    FE->>API: POST lookup
    API->>KB: Search by name, manufacturer, form
    KB-->>API: Suggestions
    U->>FE: Optional pack photo or online lookup
    U->>FE: Confirm suggestion, edit fields, accept item
    FE->>API: POST accept
    API->>API: Resolve ingredients, run Safety_Engine
    API-->>FE: Confirmed medicine and findings
    U->>FE: Propose schedule, review, accept
    API->>API: Scheduler core, create Dose_Events
    FE->>API: Poll due doses, mark taken or skipped
```

### Technology and Versions

| Area | Choice |
|------|--------|
| Backend runtime | Python 3.11 or newer, FastAPI, Pydantic v2, SQLAlchemy 2.x, `httpx`, `rapidfuzz`, `PyMuPDF`, `Pillow`, `pytesseract`, `tzdata` (needed for time zones on Windows) |
| Backend tests | `pytest`, `Hypothesis` (property-based), `pytest-asyncio` if needed, `httpx` test client |
| Frontend runtime | Node 20 or newer, React 18, Vite, Tailwind CSS, `lucide-react`, `recharts`, `react-router-dom`, `@tanstack/react-query`, `@fontsource/noto-sans-devanagari` |
| Frontend tests | `Vitest`, React Testing Library, `fast-check`, `vitest-axe` for accessibility checks |
| System tools | Tesseract OCR with the `eng` and `hin` language data (Windows installer plus `TESSERACT_CMD`) |

### Project Folder Structure

This tree is created as empty folders with `.gitkeep` files. No source code is written in this step.

```text
MediSaathi/
├── README.md                          # setup, run, test, demo walkthrough, limitations, disclaimer
├── .gitignore                         # excludes .env, storage/, node_modules/, __pycache__/
├── docs/
│   ├── architecture.md                # diagrams and module boundaries
│   ├── api-overview.md                # endpoint summary (OpenAPI is the source of truth)
│   ├── knowledge-base-format.md       # data file formats; source and review rules
│   ├── phrase-templates.md            # curated phrases; how to add a language phrase
│   ├── scheduler-rules.md             # frequency mapping, meal offsets, slot windows
│   ├── web-lookup.md                  # provider setup, trusted sources, data sent
│   ├── llm-providers.md               # choosing a provider, env variables, adding a new adapter
│   ├── demo-walkthrough.md            # step-by-step demonstration script
│   └── medical-disclaimer.md          # disclaimer text in English and Hindi
├── samples/
│   ├── prescriptions/                 # synthetic prescription images (JPG, PNG, PDF)
│   └── pack-scans/                    # synthetic medicine pack images
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── pyproject.toml                 # pytest and tool settings
│   ├── storage/                       # runtime only, git-ignored: SQLite file and uploads
│   │   └── uploads/
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory, CORS, error handlers, startup seeding
│   │   ├── config.py                  # settings from environment variables
│   │   ├── database.py                # engine, session, create_all
│   │   ├── errors.py                  # error codes and exception types
│   │   ├── logging_config.py          # redacting log filter
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       ├── health.py
│   │   │       ├── profiles.py
│   │   │       ├── prescriptions.py
│   │   │       ├── items.py
│   │   │       ├── lookup.py
│   │   │       ├── pack_scans.py
│   │   │       ├── medicines.py
│   │   │       ├── safety.py
│   │   │       ├── instructions.py
│   │   │       ├── schedule.py
│   │   │       ├── doses.py
│   │   │       ├── dashboard.py
│   │   │       ├── knowledge.py
│   │   │       └── demo.py
│   │   ├── models/                    # SQLAlchemy ORM models
│   │   ├── schemas/                   # Pydantic request and response schemas
│   │   ├── profiles/                  # profile validation and service
│   │   ├── uploads/                   # signature check, size and page limits, storage
│   │   ├── ocr/                       # OcrEngine interface, Tesseract engine, PDF handling
│   │   ├── llm_gateway/               # provider-neutral LLM access (see section 4)
│   │   │   ├── __init__.py            # public API: get_gateway, LLMGateway, error types
│   │   │   ├── types.py               # LLMRequest, LLMResponse, ProviderCapabilities, JsonMode
│   │   │   ├── base.py                # LLMProvider interface
│   │   │   ├── registry.py            # register(name, factory), create(name), registered_names()
│   │   │   ├── presets.py             # base URL and declared capabilities per provider name
│   │   │   ├── gateway.py             # JSON mode choice, call, JSON extraction, error mapping
│   │   │   ├── json_extract.py        # strips code fences and prose, finds the JSON object
│   │   │   └── providers/
│   │   │       ├── openai_compatible.py   # chat-completions adapter; openai, groq, gemini, custom are presets of it
│   │   │       └── README.md          # how to add a native adapter (for example Anthropic)
│   │   ├── search_gateway/            # provider-neutral web search access
│   │   │   ├── __init__.py
│   │   │   ├── types.py               # SearchRequest, SearchHit
│   │   │   ├── base.py                # SearchProvider interface
│   │   │   ├── registry.py
│   │   │   └── providers/
│   │   │       └── tavily.py
│   │   ├── extraction/                # prompts, schemas, grounding check, item builder
│   │   ├── regimen/                   # frequency, dose, duration, meal relation parsers
│   │   ├── knowledge/                 # ORM access, seed loader, dataset label
│   │   ├── resolver/                  # normalisation, matching, ingredient canonicalisation
│   │   ├── lookup/                    # knowledge base search, web lookup, cache
│   │   ├── safety/                    # core.py (pure), rules per check, service.py
│   │   ├── vernacular/                # phrase renderer, translation guard, service
│   │   ├── scheduling/                # core.py (pure), conflicts, config, service.py
│   │   ├── reminders/                 # dose events, status machine, sync
│   │   ├── dashboard/                 # aggregation queries
│   │   └── data/
│   │       ├── kb/                    # Demonstration_Dataset JSON files and DATASET.json
│   │       ├── phrases/               # en.json, hi.json, mwr.json
│   │       ├── trusted_sources.json
│   │       └── demo/                  # fictional demo profiles and prescription items
│   └── tests/
│       ├── unit/                      # includes llm_gateway provider contract tests
│       ├── property/                  # Hypothesis tests, one file per correctness property group
│       ├── integration/
│       └── fixtures/
└── frontend/
    ├── .env.example
    ├── package.json
    ├── vite.config.js
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── index.html
    ├── public/
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css
        ├── api/                       # fetch client and one module per resource
        ├── context/                   # ProfileContext, LanguageContext
        ├── hooks/                     # useReminders, useUploadStatus, useDoses
        ├── i18n/                      # en.json, hi.json, t() helper with English fallback
        ├── utils/                     # time, slot labels, indicator mapping
        ├── components/
        │   ├── layout/                # Header, PrimaryNav, Footer, LanguageSwitcher, DisclaimerBanner
        │   ├── common/                # Button, FormField, Modal, ProgressIndicator, ErrorMessage
        │   ├── indicators/            # SeverityBadge (four indicators), VerificationNotice
        │   ├── upload/                # FileDropZone, UploadStatusList, PackScanUploader
        │   ├── review/                # ItemEditor, FieldProvenance, SuggestionPicker, OcrTextPanel
        │   ├── safety/                # FindingCard, IssueList, CoveragePanel
        │   ├── schedule/              # Timeline, SlotGroup, DoseEntryCard, ConflictCard
        │   ├── reminders/             # ReminderBanner, DoseActionButtons
        │   └── dashboard/             # StatCard, AdherenceChart, TodayList, UpcomingList
        ├── pages/                     # Landing, PatientProfile, Dashboard, PrescriptionUpload,
        │                              # MedicineReview, SafetyAnalysis, DailySchedule,
        │                              # MedicineHistory, LanguageSettings
        └── tests/
```

### Configuration

All settings come from environment variables. `backend/.env.example` and `frontend/.env.example` list every name without secret values. The real `.env` files are git-ignored.

| Variable | Purpose | Default in example |
|----------|---------|--------------------|
| `APP_TIMEZONE` | Time zone for schedules and Missed rule | `Asia/Kolkata` |
| `DATABASE_URL` | SQLAlchemy URL | `sqlite:///./storage/medisaathi.db` |
| `UPLOAD_DIR` | Private upload folder | `./storage/uploads` |
| `MAX_UPLOAD_MB`, `MAX_FILES_PER_UPLOAD`, `MAX_PDF_PAGES` | Upload limits | `10`, `10`, `10` |
| `CORS_ORIGINS` | Allowed frontend origin | `http://localhost:5173` |
| `TESSERACT_CMD`, `OCR_LANGS`, `OCR_TIMEOUT_SECONDS` | OCR setup | empty, `eng+hin`, `60` |
| `LLM_PROVIDER` | Name of the registered provider to use: `openai`, `groq`, `gemini`, or `openai_compatible` (custom server such as a local model server or a router service) | empty (AI features off) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Used when `LLM_PROVIDER=openai` | empty |
| `GROQ_API_KEY`, `GROQ_MODEL` | Used when `LLM_PROVIDER=groq` | empty |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Used when `LLM_PROVIDER=gemini` | empty |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Used when `LLM_PROVIDER=openai_compatible`; `LLM_API_KEY` and `LLM_MODEL` also override the provider-specific values when set | empty |
| `LLM_JSON_MODE` | Optional override of the JSON output mode: `auto`, `json_schema`, `json_object`, or `prompt` | `auto` |
| `LLM_TIMEOUT_SECONDS` | Timeout per LLM call | `60` |
| `OCR_ENGINE` | Name of the registered OCR engine | `tesseract` |
| `WEB_LOOKUP_ENABLED`, `SEARCH_PROVIDER`, `SEARCH_API_KEY`, `SEARCH_TIMEOUT_SECONDS` | Optional web lookup | `false`, `tavily`, empty, `30` |
| `TRUSTED_SOURCES_FILE`, `LOOKUP_CACHE_TTL_DAYS` | Web lookup allow-list and cache | `app/data/trusted_sources.json`, `7` |
| `GRACE_WINDOW_MINUTES` | Missed-dose grace window | `60` |
| `VITE_API_BASE_URL` (frontend) | Backend base URL | `http://localhost:8000/api/v1` |

## Components and Interfaces

### 1. Profile Service (`app/profiles`)

Validates and stores the Patient_Profile (Req 1).

- `validate_profile(data) -> list[FieldError]` is pure. Rules: required fields present; age is an integer from 0 to 120; times are valid `HH:MM`.
- Time order check uses relative minutes: `rel(t) = (t - wake) mod 1440`. Valid when `0 < rel(breakfast) < rel(lunch) < rel(dinner) < rel(sleep)`. A sleep time after midnight therefore works without a special case.
- Allergies and conditions are stored as lists of free-text strings plus a normalised form used for matching.
- After any update to age, weight, allergies, conditions, or any time, the service triggers a safety recompute and marks the Accepted Daily_Schedule as Outdated (Req 1.8).
- Suggested defaults shown by the form: wake 07:00, breakfast 08:00, lunch 13:00, dinner 20:00, sleep 22:00. They are pre-filled and editable, never saved silently.

### 2. Upload Service (`app/uploads`)

- `sniff_type(first_bytes) -> "jpeg" | "png" | "pdf" | None` checks magic numbers, never the extension. It is a pure function (Req 2.1, 2.3).
- Size limit 10 MB, at most 10 files per request, PDF page limit 10, checked with PyMuPDF. Images are verified with Pillow.
- Per-file results are returned as `accepted` or `rejected` with a plain-language reason. A rejected file never blocks the others (Req 2.3, 2.4).
- Accepted files are stored as `UPLOAD_DIR/<uuid4>.<ext>`. The original file name is kept only in the database and is never logged.
- The same service accepts Pack_Scan images, limited to JPEG and PNG (Req 9.1).
- Processing runs as a FastAPI background task. Prescription status values: `uploaded`, `reading_text`, `extracting`, `needs_review`, `needs_manual_entry`, `failed` (Req 2.7, 3.5, 24.5).

### 3. OCR Engine (`app/ocr`)

- Interface: `OcrEngine.read(path) -> OcrResult(pages=[PageText(text, confidence|None, source="text_layer"|"ocr")])`.
- `TesseractOcrEngine`: Pillow grayscale and auto-contrast, then `pytesseract` with `OCR_LANGS` and a timeout. If the `hin` data is missing it falls back to `eng` and reports the fallback in the health endpoint.
- PDF pages: PyMuPDF `get_text()` first. If a page has fewer than 10 non-whitespace characters, render it at 200 dpi and run Tesseract (Req 3.2, 3.3).
- Confidence is the mean word confidence from `image_to_data` (Req 3.4).
- If the total non-whitespace characters across all pages is below 10, the Prescription becomes `needs_manual_entry` and extraction is skipped (Req 3.5).
- If Tesseract is not installed or errors, the engine raises `OcrUnavailable`; the API maps it to a plain message and manual entry (Req 3.6).
- Known limit: Tesseract reads printed text far better than handwriting. The interface leaves room for a vision-model engine later; it is not in the MVP. The README states this limit.
- Original file preview for the review screen: the API renders PDF pages and images to PNG (`GET /prescriptions/{id}/pages/{n}.png`) so the frontend only needs `<img>` tags (Req 3.7).

### 4. LLM Gateway (`app/llm_gateway`)

The LLM_Gateway is the only place that knows about vendors. The Extraction_Service, Medicine_Lookup_Service, and Vernacular_Assistant import only the public API in `app/llm_gateway/__init__.py` and never name a provider (Req 29.8, 29.9).

```mermaid
flowchart LR
    EX[Extraction_Service] --> API[LLM_Gateway public API<br/>complete_json]
    LK[Medicine_Lookup_Service] --> API
    VA[Vernacular_Assistant] --> API
    API --> REG[Provider registry<br/>name to factory]
    REG --> OAI[openai_compatible adapter]
    OAI --> P1[preset: openai]
    OAI --> P2[preset: groq]
    OAI --> P3[preset: gemini]
    OAI --> P4[preset: custom server]
    REG -.future.-> NAT[native adapter<br/>for example Anthropic]
```

**Public interface.**

| Item | Definition |
|------|------------|
| `LLMRequest` | `purpose` (`extraction`, `pack_extraction`, `web_details`, `translation`; used for logging only), `system`, `user`, `json_schema` (dict or none), `max_output_tokens`, `timeout_s`. Temperature is fixed at 0 by the gateway |
| `LLMProvider` (interface) | `name`, `capabilities`, `is_configured()`, `complete(request, json_mode) -> LLMResponse` returning raw text, model name, token usage when available, and latency |
| `ProviderCapabilities` | `json_schema` (strict schema output), `json_object` (valid JSON object mode), `system_role` (supports a system message). These are declared defaults per preset and can be overridden with `LLM_JSON_MODE` |
| `LLMGateway.complete_json(request) -> JsonResult` | Chooses the JSON mode, calls the active provider, extracts the JSON object from the text, and returns the parsed dict with provider and model names. It does not validate domain schemas; the caller validates with Pydantic |
| `get_gateway()` | Returns the gateway for the provider named in `LLM_PROVIDER` |
| `registry.register(name, factory)`, `registry.registered_names()` | Adds or lists providers |

**Provider selection** (Req 29.9, 29.10).

1. At startup `registry` registers `openai_compatible` and its presets `openai`, `groq`, and `gemini`.
2. `get_gateway()` reads `LLM_PROVIDER`, looks the name up in the registry, and asks the factory for a provider configured from the environment. Provider-specific variables (`GROQ_API_KEY`, `GROQ_MODEL`, and so on) are read only for the selected provider, so several keys can sit in one `.env` file and a single variable switches between them. `LLM_API_KEY` and `LLM_MODEL`, when set, override them.
3. An unregistered name does not stop the application. The startup log lists the registered names, `is_configured()` returns false, and AI features report `ai_unavailable` (Req 4.10, 29.10).

**Presets.** Each preset stores a default base URL and declared capabilities. The base URLs for Groq (`https://api.groq.com/openai/v1`) and Gemini (`https://generativelanguage.googleapis.com/v1beta/openai/`) come from their [Groq OpenAI compatibility page](https://console.groq.com/docs/openai) and [Gemini OpenAI compatibility page](https://ai.google.dev/gemini-api/docs/openai). The `openai` preset uses OpenAI's standard `https://api.openai.com/v1`. `LLM_BASE_URL` overrides the preset, which also covers local model servers and router services. Content was rephrased for compliance with licensing restrictions.

Model names are never hard-coded. They come from `<PROVIDER>_MODEL` or `LLM_MODEL`.

**JSON mode selection** (Req 29.11). `choose_json_mode(capabilities, override, has_schema)` is a pure function:

| Condition | Mode used |
|-----------|-----------|
| `LLM_JSON_MODE` is set to a specific mode | that mode |
| Request has a schema and provider supports strict schema output | `json_schema` |
| Provider supports JSON object output | `json_object` (schema text is added to the system prompt) |
| Otherwise | `prompt` (schema text and "return only JSON" are added to the prompt) |

Providers differ in which models accept which mode, and one source notes that Groq is not fully compatible with the OpenAI API. The gateway therefore downgrades once: if a provider returns HTTP 400 that mentions `response_format`, the gateway retries the same call with the next weaker mode and remembers the downgrade for that provider and model while the process runs. The caller's schema validation still runs after every mode (Req 4.3).

**JSON extraction** (Req 29.12). `extract_json(text)` removes Markdown code fences and surrounding prose, finds the first balanced JSON object, and parses it. If no object can be parsed it raises `LLMInvalidJson`. The function is pure.

**Errors.** All provider errors are mapped to one small set so callers never see vendor error shapes:

| Gateway error | Cause | Caller message |
|---------------|-------|----------------|
| `LLMNotConfigured` | No provider selected, name not registered, or key missing | AI features are off; manual entry offered (Req 4.10) |
| `LLMAuthError` | HTTP 401 or 403 | "The AI key was rejected. Check the settings." |
| `LLMRateLimited` | HTTP 429, with retry-after when given | "The AI service is busy. Try again in a minute." |
| `LLMUnavailable` | Network failure, timeout, HTTP 5xx | AI features unavailable; manual entry offered |
| `LLMInvalidJson` | No JSON object found in the response | The caller retries once under Req 4.4 |

The gateway does not retry on its own apart from the single mode downgrade. Retries for schema errors belong to the Extraction_Service (Req 4.4), which keeps the attempt count clear.

**Logging and privacy.** The gateway logs `purpose`, provider name, model, status, latency, and token counts. It never logs prompts or responses (Req 27.9). It sends the `Authorization` header only to the configured base URL.

**Adding a provider.** There are two cases, both documented in `docs/llm-providers.md` and `providers/README.md`:

1. *Provider with an OpenAI-style endpoint* (many hosted services and local servers): add a preset entry with a name, base URL, and capabilities, plus its `<NAME>_API_KEY` and `<NAME>_MODEL` variable names. No new adapter code is needed.
2. *Provider with its own API* (for example a native Anthropic adapter): add one class that implements `LLMProvider` (`complete`, `is_configured`, `capabilities`) and register it by name. No caller changes.

**Testing the gateway.** A provider contract test suite runs the same assertions against every registered provider using `httpx.MockTransport`: request URL, auth header, model, message layout, and `response_format` per JSON mode; response parsing; and error mapping for 401, 429, 5xx, timeout, and 400-with-`response_format`. A `FakeLLMProvider` is registered only from `tests/`, and the production registry does not contain it, so production code cannot return fabricated AI output.

### 5. Extraction Service (`app/extraction`)

Pipeline per Prescription (Req 4):

1. Build the prompt. The OCR_Text is placed inside delimiters and the system prompt states that it is data and that instructions inside it must be ignored. Only OCR_Text is sent, never profile fields (Req 27.4).
2. Call the LLM_Gateway `complete_json` with the item schema. Validate the parsed object with Pydantic. On a schema error or `LLMInvalidJson`, retry once; if it fails again, set the Prescription to `failed` and offer manual entry (Req 4.3, 4.4). Any other gateway error is mapped to the messages in section 4 (Req 4.10).
3. **Grounding check** per field: normalise both strings (case, whitespace, punctuation) and require `rapidfuzz.partial_ratio >= 80` against the OCR_Text. If a value is not found, keep it out of the item and mark the field uncertain (Req 4.5, 4.6).
4. The LLM also returns `confidence` and `source_text` per field. Confidence below 0.6, or a `source_text` that is not found in the OCR_Text, marks the field uncertain (Req 4.7, 4.8).
5. Active ingredient is taken only if the OCR_Text states one. The prompt tells the model to leave it null otherwise (Req 4.9).
6. Deterministic post-processing converts `frequency`, `dose_quantity`, `duration`, and `meal_relation_text` into structured values with `app/regimen`. If parsing fails, the structured value stays empty and the raw text is kept for the User to fix.

Item field schema returned by the LLM: `medicine_name`, `brand_name`, `manufacturer`, `active_ingredient`, `strength`, `dosage_form`, `dose_quantity`, `frequency`, `meal_relation_text`, `duration`, `special_instructions`, `doctor_name`, each with `source_text` and `confidence`.

Pack_Scan extraction uses a second schema that contains only Product_Detail fields (`brand_name`, `manufacturer`, `ingredients[]` with name and strength, `strength`, `dosage_form`) and the same grounding rules. The schema has no regimen fields, so a Regimen_Detail cannot be returned (Req 9.3 to 9.5).

### 6. Item Field Model and Review (`app/schemas/item_fields.py`, review endpoints)

Each field of a Prescription_Item is stored as a `FieldValue`:

```json
{
  "value": "650 mg",
  "provenance": "Prescription | Pack_Scan | Knowledge_Base | Web_Lookup | User_Entered",
  "original_value": "650 mg",
  "uncertain": false,
  "confirmed": false,
  "source_snippet": "Dolo 650 tab",
  "source_url": null,
  "retrieved_at": null
}
```

- Editing a field stores the new value, sets `confirmed = true`, `provenance = User_Entered`, and keeps `original_value` (Req 5.3).
- `can_accept(item) -> (bool, list[str])` is pure. It returns false when the medicine name is empty or any uncertain field is neither edited nor confirmed, and lists the field names (Req 5.5, 5.6).
- Accepting creates a Confirmed_Medicine, parses the regimen, runs the resolver, and recomputes safety (Req 5.7, 15.8).
- Marking a medicine inactive keeps its history and removes it from safety and scheduling input; its future Pending Dose_Events are cancelled (Req 5.8, 23.5).
- Review form controls for regimen fields are structured (dropdowns and checkboxes for morning, afternoon, night, bedtime pattern; interval; meal relation) so an older User can correct values without typing codes.

### 7. Medicine Knowledge Base (`app/knowledge`)

- Seed files in `app/data/kb/`: `dataset.json` (name, version, label text, `is_demonstration`), `ingredients.json`, `medicines.json`, `interactions.json`, `dose_limits.json`, `monitoring.json`, `condition_cautions.json`, `separations.json`.
- Every record and rule has `source` (a citation string or URL) and `review_status` (`demonstration_unreviewed`, `reviewed`). The loader rejects records without them (Req 6.3).
- Loader: on startup, if the knowledge tables are empty, read the files, validate each record with Pydantic, skip and log invalid records by ID only, and insert the rest (Req 6.7 to 6.9). A `--reload-kb` management command replaces the data after a file change.
- `Dataset_Label` is `"<name> v<version> – demonstration data"` and is returned by `GET /kb/meta` and attached to every finding (Req 6.10, 15.3).
- Content rules for seed authors, to be followed during implementation:
  - Include a fact only if it can be traced to a cited public source such as a regulator label or a national formulary. Leave a field empty rather than guess.
  - Keep ingredient synonyms (for example, alternative international names) in `ingredients.json`.
  - The dataset must cover the demo scenarios: two brands sharing one ingredient, one documented interaction, one narrow-therapeutic-window ingredient, and one timing-separation rule.

### 8. Resolver (`app/resolver`)

- `normalize_name(s)`: lowercase, Unicode NFKC, remove punctuation, collapse spaces. A trailing strength number such as `650` is also returned as a hint.
- `match_medicine(name, brand, manufacturer, kb) -> MatchResult`:
  - exact normalised equality with a brand or generic name → one candidate, `match_type = exact` → auto-link (Req 7.2);
  - otherwise `rapidfuzz` candidates with score at least 70, top 5 → `match_type = candidates`, never linked until the User picks one (Req 7.3);
  - nothing → `unidentified` unless the medicine already has ingredients from a confirmed source (Req 7.4).
- `canonicalize_ingredient(name, kb) -> Canonical | Unmapped` uses the synonym list; it is idempotent (Req 7.8, 7.9).
- When a medicine is linked to a knowledge base record, its `medicine_ingredient` rows are filled from the record with provenance `Knowledge_Base`. Confirmed pack or web ingredients are stored the same way with their own provenance. The Safety_Engine reads only these rows.
- Shared ingredients across medicines are found by the Safety_Engine from these rows (Req 7.7).

### 9. Lookup Service (`app/lookup`)

**Knowledge base search** (Req 8.1, 8.2): normalise the name, score candidates by name similarity (weight 0.7) and manufacturer similarity (weight 0.3, only when a manufacturer is given), prefer the same dosage form, and return up to 5 `EnrichmentSuggestion` objects with `source_type = kb`.

**Web lookup** (Req 8.3 to 8.8, 8.10, 8.16), only when `WEB_LOOKUP_ENABLED=true`, a search key is configured, and the profile has acknowledged the web notice:

1. Build the outgoing payload from exactly three fields: medicine name, manufacturer, dosage form (Req 8.5). A function `build_search_query(item)` accepts the whole item and returns only these.
2. Check the cache (`lookup_cache`, keyed by the three normalised fields, TTL `LOOKUP_CACHE_TTL_DAYS`).
3. Call the Search_Gateway (`SearchProvider` interface, selected by `SEARCH_PROVIDER`, same registry pattern as the LLM_Gateway) with `include_domains` set to the Trusted_Source_List. After the response, drop any hit whose host is not on the list or a subdomain of a listed domain (Req 8.6, 29.8).
4. For each remaining hit (maximum 5), send the page text and the requested medicine name through the LLM_Gateway with the Product_Detail schema. Each returned value must be grounded in the page text by the same check as in the Extraction Service; ungrounded values are removed and never filled from model knowledge (Req 8.7, 8.8, 27.6).
5. A suggestion needs at least one grounded active ingredient. Equal suggestions from several pages are merged and list all sources.
6. Each suggestion stores `source_url`, `source_snippet`, `source_tier` (`official` or `pharmacy_listing`, from the trusted sources file), `retrieved_at`, and `match_score`.
7. Timeouts, a missing key, search provider errors, or any LLM_Gateway error raise `LookupUnavailable`, and the UI offers Pack_Scan and manual entry (Req 8.16).

The lookup returns Product_Details only. Its output type has no regimen fields. It never writes to the knowledge base tables (Req 8.9, 8.10). The service checks that the profile has stored the consent time before any web call (Req 8.4).

`trusted_sources.json` format: a list of `{ "domain": "...", "tier": "official|pharmacy_listing", "note": "..." }`. The starter list in the repository is a proposal for the project owner to review. Using the search provider's returned text, and not scraping pages directly, avoids breaking site terms. `docs/web-lookup.md` explains this.

**Applying a suggestion** (Req 8.11 to 8.14, 8.17): the User picks one suggestion (none preselected) and confirms. The service writes the Product_Details into the item's fields as `FieldValue` objects with the suggestion's provenance, source URL, and retrieval date, and keeps the item in review. If a written value differs from a Prescription-provenance value for strength or ingredient, both are kept: the prescription value in `rx_stated`, the confirmed value in the field. The Safety_Engine then raises a product-mismatch finding.

### 10. Pack Scan (`app/extraction` and `app/api/v1/pack_scans.py`)

- Upload (JPEG or PNG, same limits) → OCR → pack extraction → `pack_scan.extracted` stored (Req 9.1 to 9.4).
- The review screen shows the pack image, extracted Product_Details, and current item values side by side. The User confirms each value (Req 9.6).
- Name check: `rapidfuzz` similarity between the pack brand or generic name and the item name below 60 shows a "this may be a different medicine" warning and requires an explicit confirm-mismatch flag in the apply request (Req 9.7).
- Confirmed values are written with provenance `Pack_Scan` (Req 9.8). If OCR returns no usable text, the API returns `pack_unreadable` and the UI asks for a clearer photo (Req 9.9).

### 11. Regimen Parser (`app/regimen`)

Pure functions that convert text to structured values. They never raise on bad input; they return an `unknown` result.

| Function | Input examples | Output |
|----------|----------------|--------|
| `parse_frequency` | `1-0-1`, `1-1-1-1`, `OD`, `BD`, `TDS`, `QID`, `twice daily`, `every 8 hours`, `at 8 AM and 8 PM`, `SOS`, `HS`, `दिन में दो बार` | `FrequencySpec(kind, pattern, fixed_times, interval_hours, doses_per_day)` where `kind ∈ {pattern, times_per_day, fixed_times, interval, as_needed, unknown}` |
| `parse_dose_quantity` | `1`, `½`, `1/2`, `0.5`, `5 ml`, `2 tabs` | `Quantity(value: Decimal, unit)` or unknown |
| `parse_duration` | `5 days`, `2 weeks`, `1 month`, `ongoing`, `continue` | `Duration(days: int \| None, ongoing: bool)` or unknown |
| `parse_meal_relation` | `before food`, `AC`, `after meals`, `PC`, `with food`, `empty stomach`, `at bedtime`, `HS` | `MealRelation` enum |
| `format_frequency` | `FrequencySpec` | canonical text such as `1-0-1` or `every 8 hours` |

`daily_units(spec, quantity) -> Decimal | None` returns the units per day when the kind is `pattern` (sum of the pattern), `times_per_day`, `fixed_times`, or `interval` (24 ÷ N, only when it divides evenly); otherwise `None`. A `pattern` entry is the quantity for morning, afternoon, night, and optional bedtime (Req 12.2).

### 12. Safety Engine (`app/safety`)

Pure core: `analyze(patient: PatientFacts, medicines: Sequence[MedicineFacts], kb: KnowledgeSnapshot) -> AnalysisResult`.

Inputs are frozen data classes. The function sorts its inputs by ID first, so the result does not depend on input order (Req 15.1). It never changes its inputs (Req 12.6).

**Checks** (each is its own module under `app/safety/checks/`):

| Check | Logic | Output |
|-------|-------|--------|
| Duplicate ingredient (Req 10) | Group active medicines by canonical ingredient ID, or by normalised text for unmapped names. Groups with 2 or more medicines produce a finding listing medicines, prescriptions, and doctors. | `duplicate_ingredient`. Severity Caution, or High_Priority when the limit is exceeded. |
| Cumulative exposure (Req 10.3 to 10.5) | For each medicine: ingredient strength in mg × `daily_units`. Mass units `mcg`, `mg`, `g` are converted to mg. A per-unit strength needs a tablet-like dose unit; a per-ml strength needs a ml dose unit. Any other combination, a missing value, or an unknown unit stops the calculation for that group. Totals are summed with `Decimal`. | Exposure value in the finding details, or `verification_required` with a reason code |
| Dose limit (Req 10.5, 12.3, 12.4) | Rule applies when the patient age is within the rule's age band. Total exposure strictly greater than the limit creates a High_Priority finding with limit, band, and source. A single-medicine excess becomes a `dose_limit` finding; a multi-medicine excess raises the duplicate finding to High_Priority. If rules exist for the ingredient but none fits the age, an Information `check_not_performed` finding is added. | findings |
| Interaction (Req 11) | For each unordered pair of ingredient references present, look up rules by ingredient or by class. Severity, explanation, and source are copied from the rule. A fixed "ask your doctor or pharmacist" recommendation key is attached. Incomplete coverage is noted for unidentified or unmapped items. | `interaction` |
| Missing and ambiguous information (Req 12.1, 12.2) | Missing strength, dose quantity, frequency, or duration → `missing_information` listing fields. Frequency kind `unknown` or `as_needed` → `ambiguous_information`; the medicine is excluded from exposure. | Caution with `verification_required` |
| Prescription conflict (Req 12.5) | Same knowledge base record, different daily units or frequency across two prescriptions. | `prescription_conflict` with `verification_required` |
| Monitoring (Req 13) | Ingredient flagged `narrow_window` → `monitoring` finding with rule guidance and source. If neither `monitoring_note` nor `special_instructions` contains a keyword from the rule's `keywords`, add `verification_required` and the label "monitoring information not recorded". | `monitoring` |
| Allergy (Req 14.1, 14.3) | Normalised allergy strings (singular/plural folded) compared to brand name, canonical ingredient, synonyms, and ingredient classes. Unmatched entries are returned as `unchecked_allergies`. | `allergy` High_Priority |
| Condition caution (Req 14.2) | Rule links ingredient or class to a condition term; matched against normalised patient conditions. | `condition_caution` Caution |
| Product mismatch (Req 7.5, 8.17) | Prescription-stated strength or ingredient text differs from the confirmed value or from the linked record. | `product_mismatch` with `verification_required` |
| Unidentified and unmapped (Req 7.4, 8.18) | No ingredients from any source → `unidentified_medicine`. Ingredient name not canonicalisable → `unmapped_ingredient` stating that interaction and dose-limit checks are incomplete. | with `verification_required` |

**Finding shape** (Req 15.3):

```json
{
  "id": "sha256 fingerprint of type, sorted medicine IDs, ingredient, rule ID",
  "inputs_hash": "sha256 of dose, frequency, strength values of the involved medicines",
  "type": "interaction",
  "severity": "information | caution | high",
  "verification_required": true,
  "indicator": "information | caution | high_priority | verification_required",
  "medicine_ids": [3, 7],
  "ingredient": "…",
  "message_key": "finding.interaction.title",
  "params": { },
  "explanation": { "en": "…", "hi": "… or null" },
  "source": "citation text or URL",
  "dataset_label": "…",
  "details": { }
}
```

`indicator` is derived by one function: severity `high` → `high_priority`; else `verification_required` flag → `verification_required`; else the severity name. `AnalysisResult` also returns `coverage` (ingredients without dose-limit rules, ingredients without interaction rules, unchecked allergies) so the UI can say what was not checked.

**Service** (`safety/service.py`): builds `MedicineFacts` from the database, runs `analyze`, stores a `safety_run` row, and applies review state. Reviewed state is kept only when `id` matches a stored review and its `inputs_hash` equals the new `inputs_hash`; otherwise the review row is removed and the issue is Open (Req 16.1 to 16.5). The service recomputes after any change listed in Req 1.8 and 15.8. No endpoint changes a medicine as a result of a finding (Req 15.7).

### 13. Vernacular Assistant (`app/vernacular`)

- Phrase files `en.json`, `hi.json`, `mwr.json` map keys to text with `{placeholders}`. Keys cover meal relations, slot names, frequency labels, finding titles, the Verification_Notice, missed-dose guidance, general warnings, and "if unclear" guidance.
- `render_phrase(key, lang, params) -> Rendered(text, language_used, fallback_used)`:
  - English and Hindi must contain every key (a key-parity test enforces it).
  - Marwari entries are optional and carry `reviewed: false` until a native speaker checks them. A missing Marwari key falls back to Hindi with `fallback_used = true`, and the UI shows the notice (Req 17.5).
- Required Hindi meal phrases: before food `खाना खाने से पहले`; after food `खाना खाने के बाद`; with food `खाने के साथ`; at bedtime `सोने से पहले` (Req 17.3).
- Dose, strength, and every number are inserted into templates from stored text exactly as written, with ASCII digits. They are passed as parameters and never go through the LLM (Req 17.4).
- `render_instruction_card(medicine, lang)` returns: when to take (from the schedule entry or the regimen), food instruction, purpose (from the sourced indication, otherwise the "not available, ask your doctor or pharmacist" phrase), warnings from the knowledge base, and the "if unclear" phrase (Req 17.9 to 17.11).
- Free-text special instructions: `translate_instruction(text, lang)` calls the LLM, then applies a numeric guard: every digit run in the source must appear in the output. On failure or LLM outage it returns the original text with a notice. Results are labelled machine-translated and cached by hash (Req 17.6 to 17.8).
- Safety finding text in Hindi uses curated titles and Verification_Notice. A rule explanation is shown in Hindi only if the rule has curated `explanation_hi`; otherwise English with a notice (Req 17.12).
- No other medical text is generated (Req 17.13).

### 14. Scheduler (`app/scheduling`)

Pure core: `propose(profile_times: RoutineTimes, medicines: Sequence[RegimenFacts], rules: SeparationRules, config: SchedulerConfig) -> ScheduleResult(entries, conflicts, unscheduled, as_needed, assumptions)`.

**Time model.** Convert every clock time to `rel = (t - wake) mod 1440`. The waking length is `L = (sleep - wake) mod 1440`. A time is inside the Waking_Period when `0 <= rel <= L`. Outputs convert back to clock time (D8).

**Documented defaults** (`scheduling/config.py`, copied into `docs/scheduler-rules.md` and shown in the UI as "assumptions"):

| Setting | Default |
|---------|---------|
| Before food offset | 30 minutes before the meal |
| After food offset | 30 minutes after the meal |
| With food | at the meal time |
| Empty stomach | 60 minutes before the meal |
| At bedtime | 30 minutes before sleep time |
| Unspecified meal relation | at the meal time, labelled assumed |
| Same-time tolerance for incompatible relations | 15 minutes |
| First dose for interval frequencies | wake-up time, labelled assumed |
| Event cut-off after acceptance | events only for times later than the acceptance moment |

**Frequency mapping** when the prescription gives a count but no times and no pattern (each result labelled `assumed`):

| Doses per day | Anchors |
|---------------|---------|
| 1 (OD) | breakfast |
| 2 (BD) | breakfast, dinner |
| 3 (TDS) | breakfast, lunch, dinner |
| 4 (QID) | breakfast, lunch, dinner, bedtime |
| 5 or more | not mappable: listed as unscheduled with the reason |

A `pattern` such as `1-0-1` is explicit: morning, afternoon, and night map to breakfast, lunch, and dinner, so the basis is `meal rule`, not `assumed`. `fixed_times` use exactly the stated clock times (Req 19.3). `interval` places doses every N hours from the first dose; any dose whose time is outside the Waking_Period is not placed, is listed in the conflict with its computed time, and nothing is moved (Req 19.6, 20.1, 20.5, 20.7). As-needed medicines go to `as_needed` and create no entries or reminders (Req 19.7). Medicines without a definite frequency go to `unscheduled` with the reason (Req 19.8).

**Slots.** A dose tied to a meal takes its slot from the meal and relation: breakfast before or empty stomach → Before breakfast; breakfast after or with → After breakfast; any lunch relation → Afternoon (with the lunch label kept); dinner before or empty stomach → Before dinner; dinner after or with → After dinner; at bedtime → Bedtime (Req 21.4). A dose with only a clock time takes its slot from windows built from the routine:

| Slot | Window (clock time `t`) |
|------|-------------------------|
| Early morning | wake ≤ t < breakfast − before offset |
| Before breakfast | breakfast − before offset ≤ t < breakfast |
| After breakfast | breakfast ≤ t < breakfast + 120 min |
| Afternoon | breakfast + 120 min ≤ t < dinner − before offset |
| Before dinner | dinner − before offset ≤ t < dinner |
| After dinner | dinner ≤ t < dinner + 120 min |
| Bedtime | dinner + 120 min ≤ t ≤ sleep |

Windows are computed in relative minutes and clipped so they stay ordered. The mapping is total and non-decreasing in `t` (Req 19.2, 21.1).

**Conflicts** (`scheduling/conflicts.py`; all give plain-language keys for the Vernacular_Assistant, never change a time):

| Type | Detected when | Req |
|------|---------------|-----|
| `outside_waking_period` | An explicit time, or a time derived from a meal offset, has `rel < 0` or `rel > L` | 20.1, 20.2 |
| `incompatible_meal_relations` | Two entries differ by less than the tolerance and their relations are incompatible: empty stomach with after food or with food, or before food with after food | 20.3 |
| `separation_rule` | A separation rule requires a minimum gap between two ingredients and two entries are closer; the rule text and source are included | 20.4 |
| `interval_does_not_fit` | `24/N` doses are required but fewer fit inside the Waking_Period | 20.5 |

Each Dose_Entry stores `basis ∈ {explicit_time, meal_rule, interval, assumed_mapping}` and `assumed: bool` (Req 19.9).

**Service.** `propose` stores a `daily_schedule` with status `proposed`. `accept` sets it to `accepted`, marks the previous accepted schedule `superseded`, cancels the superseded schedule's future Pending events, and asks the Reminder_Service to create events. Conflicts get the same Open or Reviewed handling as findings (Req 16).

A schedule whose inputs changed gets status `outdated` but stays in effect: its events keep running, except for medicines that became inactive or were deleted, whose future events are cancelled. The UI asks the User to review and accept a new schedule (Req 19.11).

### 15. Reminder Service (`app/reminders`)

- `create_events(schedule, from_dt, until_date)`: one `dose_event` per entry per date, unique on `(entry_id, date)`. Today's events are created only for times after the acceptance moment. Events are created for today and the next 6 days at acceptance, and extended on each app open for medicines that are ongoing or still within their duration. Duration is counted from `start_date` (default: acceptance date) (Req 22.1).
- Status values `Pending`, `Taken`, `Skipped`, `Missed`.
- `sync(now)`: sets every Pending event whose scheduled time plus the Grace_Window is earlier than `now` to Missed. It is idempotent and never changes Taken or Skipped (Req 22.6, 22.10).
- `set_status(event, new, now)`: the User may set Taken, Skipped, or back to Pending (undo) only while the Grace_Window has not passed. Missed is set only by `sync`. A Taken or Skipped event can be corrected to the other value. Every change writes a `dose_event_log` row with old status, new status, and time (Req 22.4, 22.5, 22.9).
- Due list: `GET /profiles/{pid}/doses/due` returns Pending events with scheduled time ≤ now and still inside the Grace_Window. Missed events carry the `missed_guidance_key`, which renders the "do not take a double dose, ask your doctor or pharmacist" text (Req 22.7, 22.8).
- The frontend `useReminders` hook polls every 30 seconds, plus once on load after calling `sync`. It shows an in-app banner with `aria-live`, and a browser notification when permission is granted (Req 22.2, 22.3). The Language Settings and reminder panels state that reminders only work while the app is open (Req 22.11).

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Taken: User marks taken
    Pending --> Skipped: User marks skipped
    Pending --> Missed: Grace_Window passes (sync)
    Missed --> Taken: User corrects
    Missed --> Skipped: User corrects
    Taken --> Skipped: User corrects
    Skipped --> Taken: User corrects
    Taken --> Pending: Undo within Grace_Window
    Skipped --> Pending: Undo within Grace_Window
```

### 16. Dashboard Service (`app/dashboard`)

`GET /profiles/{id}/dashboard` returns counts and lists (Req 24):

- active medicine count and prescription count;
- duplicate and interaction finding counts by indicator;
- Open_Issue count = open findings + open conflicts + items still awaiting review (Req 5.9);
- `safety_status`: `not_checked` when no medicines are confirmed or no `safety_run` exists, otherwise `checked`. The UI prints "not yet checked" instead of zero when the status is `not_checked` (Req 24.8);
- today's events, next three upcoming Pending events, and 7-day counts of Taken, Skipped, and Missed.

### 17. REST API (`/api/v1`)

| Area | Endpoints |
|------|-----------|
| Health and meta | `GET /health`, `GET /kb/meta`, `GET /kb/medicines?q=` |
| Profiles | `POST /profiles`, `GET /profiles`, `GET /profiles/{pid}`, `PUT /profiles/{pid}`, `DELETE /profiles/{pid}`, `POST /profiles/{pid}/consents` (`ai`, `web`) |
| Demo | `POST /demo/load` |
| Prescriptions | `POST /profiles/{pid}/prescriptions` (multipart, several files), `POST /profiles/{pid}/prescriptions/manual`, `GET /profiles/{pid}/prescriptions`, `GET /prescriptions/{id}`, `GET /prescriptions/{id}/pages/{n}.png`, `POST /prescriptions/{id}/retry`, `DELETE /prescriptions/{id}` |
| Items | `GET /prescriptions/{id}/items`, `POST /prescriptions/{id}/items`, `PATCH /items/{id}`, `DELETE /items/{id}`, `POST /items/{id}/accept` |
| Enrichment | `POST /items/{id}/lookup`, `POST /items/{id}/lookup/web`, `POST /items/{id}/suggestions/{sid}/apply` |
| Pack scans | `POST /items/{id}/pack-scans`, `GET /pack-scans/{id}`, `POST /pack-scans/{id}/apply` |
| Medicines | `GET /profiles/{pid}/medicines`, `PATCH /medicines/{id}` (monitoring note, active flag, regimen fields), `GET /medicines/{id}/candidates`, `POST /medicines/{id}/link`, `DELETE /medicines/{id}` |
| Safety | `POST /profiles/{pid}/safety/analyze`, `GET /profiles/{pid}/safety?lang=`, `POST /profiles/{pid}/issues/review`, `DELETE /profiles/{pid}/issues/review/{key}` |
| Instructions | `GET /profiles/{pid}/instructions?lang=`, `GET /phrases?lang=` |
| Schedule | `POST /profiles/{pid}/schedule/propose`, `GET /profiles/{pid}/schedule?lang=`, `POST /schedule/{id}/accept` |
| Doses | `GET /profiles/{pid}/doses`, `GET /profiles/{pid}/doses/due`, `POST /profiles/{pid}/doses/sync`, `POST /doses/{id}/status` |
| Dashboard | `GET /profiles/{pid}/dashboard` |

All bodies use Pydantic models. FastAPI publishes the OpenAPI document at `/docs` (Req 29.1, 29.2). Health returns `ocr_available`, `ocr_languages`, `llm_configured`, `llm_provider`, `llm_model`, `llm_providers_registered`, `web_lookup_configured`, `search_provider`, `kb_loaded`, and `dataset_label` (Req 29.7). It never returns keys.

### 18. Frontend (`frontend/src`)

**Routes and pages** (Req 25.1): `/` Landing; `/profile`; `/dashboard`; `/upload`; `/review/:prescriptionId`; `/safety`; `/schedule`; `/history`; `/settings/language`. A `RequireProfile` wrapper redirects to `/profile` when no profile is selected (Req 25.10).

**State.** `ProfileContext` stores the active profile ID in `localStorage`. `LanguageContext` holds interface language and instruction language, stored per profile (Req 18.3, 18.5). TanStack Query handles server data, polling of upload status every 2 seconds, and cache invalidation after medicine or profile changes.

**i18n.** `i18n/en.json` and `i18n/hi.json` hold nested keys. `t(key, params)` returns Hindi if present, otherwise English, otherwise an empty-safe generic label; it never returns a raw key (Req 18.4). `document.documentElement.lang` follows the interface language. Switching language re-renders without a reload (Req 18.3). Instruction language can differ and drives schedule and instruction text (Req 18.6).

**Layout and accessibility** (Req 25):

- Root font size 18 px; headings scale from it; Noto Sans Devanagari bundled with `@fontsource` so Hindi renders offline.
- Interactive elements use at least `min-h-12 min-w-12` (48 px at an 18 px root, above the 44 px floor).
- Visible focus ring on every control (`focus-visible:ring-4`); full keyboard operation; landmarks and skip link.
- Layout is mobile first with a bottom navigation bar on narrow screens and a top navigation bar on wide screens. Every item has a text label. No horizontal scrolling from 360 px to 1440 px.
- Colour tokens are chosen to pass 4.5:1 contrast and are checked with `vitest-axe` plus a unit test of the token pairs.
- Four indicators, each with distinct icon, colour, and text (Req 24.7, 25.6):

| Indicator | Icon (lucide-react) | Label (English) |
|-----------|---------------------|-----------------|
| Information | `Info` | Information |
| Caution | `TriangleAlert` | Caution |
| High priority | `OctagonAlert` | High priority |
| Verification required | `Stethoscope` | Ask your doctor or pharmacist |

  Icon names are confirmed against the installed `lucide-react` version during implementation.
- Error messages come from a keyed table that maps backend error codes to plain sentences with the next step in both languages (Req 25.9).

**Key screens.**

- *Prescription Upload*: multi-file drop zone, per-file status list with progress and plain rejection reasons, "enter manually" button, AI notice dialog before the first AI action. The dialog reads `llm_provider` from the health endpoint and names the provider that will receive the text, for example "sent to Groq" (Req 2.7, 2.8, 26.4, 27.7).
- *Extracted Medicines Review*: left panel shows the page images and OCR text; right panel lists items. Each field shows a provenance chip. Uncertain fields show an icon and the text "Please check". The "Find details" button opens the suggestion picker (knowledge base results first, then "Look up online" and "Scan the pack"). The Accept button stays disabled with a list of what needs attention (Req 5, 8, 9).
- *Safety Analysis*: Open_Issues first sorted by severity, then Reviewed issues, then the coverage panel; every Caution and High finding carries the Verification_Notice; the Dataset_Label is shown at the top; the "no issues found in this dataset, not a confirmation of safety" text appears when the list is empty (Req 11.6, 15.4 to 15.6, 16).
- *Daily Schedule*: banner for Proposed status, conflicts above the timeline, seven-slot timeline hiding empty slots, tap a dose card to see why the time was chosen (Req 21).
- *History*: grouped by day with filters and daily counts (Req 23).
- *Dashboard*: stat cards, today's list, upcoming list, Recharts stacked bar chart for the last 7 days (Req 24).

## Data Models

```mermaid
erDiagram
    PATIENT_PROFILE ||--o{ PRESCRIPTION : has
    PATIENT_PROFILE ||--o{ CONFIRMED_MEDICINE : has
    PATIENT_PROFILE ||--o{ SAFETY_RUN : has
    PATIENT_PROFILE ||--o{ ISSUE_REVIEW : has
    PATIENT_PROFILE ||--o{ DAILY_SCHEDULE : has
    PRESCRIPTION ||--o{ PRESCRIPTION_ITEM : contains
    PRESCRIPTION_ITEM ||--o{ PACK_SCAN : has
    PRESCRIPTION_ITEM ||--o{ ENRICHMENT_SUGGESTION : has
    PRESCRIPTION_ITEM ||--o| CONFIRMED_MEDICINE : becomes
    CONFIRMED_MEDICINE ||--o{ MEDICINE_INGREDIENT : has
    DAILY_SCHEDULE ||--o{ DOSE_ENTRY : has
    DOSE_ENTRY ||--o{ DOSE_EVENT : produces
    DOSE_EVENT ||--o{ DOSE_EVENT_LOG : logs
    KB_MEDICINE ||--o{ KB_MEDICINE_INGREDIENT : has
    KB_INGREDIENT ||--o{ KB_MEDICINE_INGREDIENT : used_in
    KB_INGREDIENT ||--o{ KB_INTERACTION_RULE : in
    KB_INGREDIENT ||--o{ KB_DOSE_LIMIT_RULE : limited_by
    KB_INGREDIENT ||--o{ KB_MONITORING_RULE : monitored_by
    CONFIRMED_MEDICINE }o--o| KB_MEDICINE : linked_to
```

### Tables

| Table | Main columns |
|-------|--------------|
| `patient_profile` | id, name, age, weight_kg (nullable), preferred_language, interface_language, instruction_language, allergies (JSON list), conditions (JSON list), wake_time, sleep_time, breakfast_time, lunch_time, dinner_time, is_demo, ai_consent_at, web_consent_at, created_at, updated_at |
| `prescription` | id, profile_id, source_type (`file`, `manual`), original_filename, stored_path, mime_type, page_count, status, status_detail, ocr_pages (JSON: text, confidence, source), created_at |
| `prescription_item` | id, prescription_id, fields (JSON map of `FieldValue`), rx_stated (JSON: strength and ingredient as written on the prescription), state (`pending`, `accepted`, `rejected`) |
| `pack_scan` | id, item_id, stored_path, status, ocr_text, extracted (JSON of Product_Details with snippets), created_at |
| `enrichment_suggestion` | id, item_id, source_type (`kb`, `web`), payload (JSON of Product_Details), source_url, source_snippet, source_tier, retrieved_at, match_score, state |
| `lookup_cache` | key (hash), payload (JSON), retrieved_at |
| `confirmed_medicine` | id, profile_id, prescription_id, item_id, display_name, brand_name, manufacturer, dosage_form, kb_medicine_id (nullable), match_type, rx_strength_text, rx_ingredient_text, dose_text, units_per_dose, dose_unit, frequency_kind, frequency_text, pattern (JSON), fixed_times (JSON), interval_hours, doses_per_day, meal_relation, duration_days, duration_ongoing, special_instructions, monitoring_note, doctor_name, active, start_date, parse_status, created_at |
| `medicine_ingredient` | id, medicine_id, name_raw, canonical_ingredient_id (nullable), strength_value (Decimal), strength_unit (`mcg`, `mg`, `g`, `IU`, other), strength_basis (`per_unit`, `per_ml`), provenance, source_url |
| `safety_run` | id, profile_id, computed_at, dataset_version, findings (JSON), coverage (JSON), inputs_hash |
| `issue_review` | id, profile_id, kind (`safety`, `schedule`), fingerprint, inputs_hash, note, reviewed_at |
| `daily_schedule` | id, profile_id, status (`proposed`, `accepted`, `outdated`, `superseded`), result (JSON: conflicts, unscheduled, as_needed, assumptions), created_at, accepted_at |
| `dose_entry` | id, schedule_id, medicine_id, clock_time, slot, basis, assumed, dose_text |
| `dose_event` | id, profile_id, entry_id, medicine_id, local_date, scheduled_time, status, acted_at, created_at; unique (entry_id, local_date) |
| `dose_event_log` | id, event_id, old_status, new_status, changed_at |
| `translation_cache` | hash, language, text, created_at |
| `kb_dataset` | id, name, version, label, is_demonstration, loaded_at |
| `kb_ingredient` | id, canonical_name, synonyms (JSON), classes (JSON), narrow_window, source, review_status |
| `kb_medicine` | id, brand_name, manufacturer, generic_name, dosage_form, therapeutic_class, indication_text, indication_source, warnings (JSON), source, review_status |
| `kb_medicine_ingredient` | medicine_id, ingredient_id, strength_value, strength_unit, strength_basis |
| `kb_interaction_rule` | id, a_kind, a_ref, b_kind, b_ref (`kind` is `ingredient` or `class`), severity (`information`, `caution`, `high`), source_severity_label, explanation_en, explanation_hi (nullable), source, review_status |
| `kb_dose_limit_rule` | id, ingredient_id, age_min, age_max, max_daily_amount, unit, note, source, review_status |
| `kb_monitoring_rule` | id, ingredient_id, guidance_en, guidance_hi (nullable), keywords (JSON), source, review_status |
| `kb_condition_rule` | id, a_kind, a_ref, condition_terms (JSON), severity, explanation_en, explanation_hi (nullable), source, review_status |
| `kb_separation_rule` | id, a_ref, b_ref, min_gap_minutes, explanation_en, source, review_status |

Deleting a profile removes all rows that reference it and the stored files (Req 27.10). Foreign keys use `ON DELETE CASCADE`, and the service also deletes files from disk.

### Core Data Classes (pure layer)

- `PatientFacts(age, weight_kg|None, allergies_norm, conditions_norm)`
- `MedicineFacts(id, display_name, brand_norm, prescription_id, doctor, kb_medicine_id|None, ingredients[IngredientFact], daily_units|None, dose_unit, frequency_kind, duration_known, strength_text, rx_strength_text, rx_ingredient_text, monitoring_note, special_instructions, unidentified)`
- `IngredientFact(canonical_id|None, name_norm, strength_value|None, strength_unit|None, basis, provenance)`
- `KnowledgeSnapshot(ingredients, interaction_rules, dose_limits, monitoring_rules, condition_rules, separation_rules, dataset_label)`
- `RoutineTimes(wake, sleep, breakfast, lunch, dinner)`, `RegimenFacts(medicine_id, display_name, frequency, quantity, meal_relation, ingredients_canonical)`

All are frozen, hashable data classes so the cores cannot mutate them.

### Knowledge Base File Example (shape only)

```json
{
  "id": "rule-int-001",
  "a": {"kind": "ingredient", "ref": "ING-..."},
  "b": {"kind": "ingredient", "ref": "ING-..."},
  "severity": "high",
  "source_severity_label": "as labelled by the cited source",
  "explanation_en": "text taken from or summarised from the cited source",
  "explanation_hi": null,
  "source": "citation or URL",
  "review_status": "demonstration_unreviewed"
}
```

## Error Handling

Errors use one JSON shape: `{"error": {"code": "...", "message": "...", "fields": [...], "error_id": "..."}}`.

| Situation | Handling | Req |
|-----------|----------|-----|
| Validation failure | HTTP 422 mapped to a 4xx `validation_error` with field names and plain messages, no internal details | 26.1 |
| Unknown profile or resource | HTTP 404 `not_found` | 26.6 |
| Unexpected exception | HTTP 500 `internal_error` with an `error_id`; details logged without patient data | 26.2 |
| Rejected upload file | Per-file result with `reason` (`unsupported_type`, `too_large`, `too_many_pages`, `unreadable`) | 2.3 to 2.6 |
| OCR missing or failing | `ocr_unavailable`; prescription set to `needs_manual_entry` | 3.6 |
| No readable text | Status `needs_manual_entry`; extraction skipped | 3.5 |
| LLM not configured, provider name not registered, unreachable, or timed out | `ai_unavailable`; OCR text kept; manual entry offered | 4.10, 29.10 |
| LLM key rejected | `ai_auth_failed`; plain message to check the AI settings; manual entry offered | 4.10 |
| LLM rate limit reached | `ai_rate_limited`; plain message to try again in a minute; manual entry offered | 4.10 |
| LLM schema error twice | Prescription `failed`; retry or manual entry | 4.4 |
| Processing over 60 seconds | Operation stopped; prescription `failed`; retry or manual entry | 26.5 |
| Missing consent | HTTP 403 `consent_required`; UI shows the notice dialog | 8.4, 27.7 |
| Web lookup off, missing key, timeout | `lookup_unavailable`; Pack_Scan and manual entry offered | 8.16 |
| Pack unreadable | `pack_unreadable`; ask for a clearer photo | 9.9 |
| Pack name mismatch without confirmation | HTTP 409 `pack_mismatch_unconfirmed` | 9.7 |
| Invalid dose status change | HTTP 409 `invalid_status_change` | 22.9 |
| Backend unreachable | Frontend shows "service not reachable" with a Retry button; no raw error | 26.3 |
| Duplicate submission while processing | Submit button disabled while status is in progress; server returns 409 for a repeated retry | 26.4 |

Logging uses a redacting filter. It writes IDs, counts, error codes, and timings. It never writes patient names, OCR_Text, file names, file contents, API keys, or request bodies (Req 27.2, 27.9). The CORS middleware allows only `CORS_ORIGINS` (Req 27.11).

## Testing Strategy

**Layers.**

- *Property-based tests* (Hypothesis on the backend, fast-check on the frontend) for pure logic: parsers, validators, matching, safety checks, scheduler, status machine, filters, i18n fallback, and redaction. Each property test runs at least 100 examples (`settings(max_examples=100)`; fast-check `numRuns: 100`) and is tagged `Feature: medisaathi-medication-clarity, Property N: <title>`.
- *Example tests* for specific behaviours: the four Hindi meal phrases, the validation messages, the consent dialog, the disabled Accept button states, and the demo scenarios.
- *Integration tests* with FastAPI `TestClient`, a temporary SQLite database, a scripted fake LLM and fake search client, and `tests/fixtures` images. They cover upload to review, enrichment, acceptance, safety, schedule acceptance, dose tracking, deletion cascade, and error mapping. They run with Tesseract when installed and skip OCR cases otherwise.
- *Smoke tests*: the import-isolation test for `app/safety` and `app/scheduling`, `phrases` key parity between `en.json` and `hi.json`, seed file validation, environment example completeness, OpenAPI presence, and the health endpoint.
- *UI tests*: Vitest and React Testing Library for components, `vitest-axe` for accessibility, and viewport checks at 360 px and 1440 px for layout.
- *Not property tested*: visual rendering, text size and touch target sizes, colour contrast values, keyboard focus, browser notifications, documentation content, and configuration. These use example tests, `vitest-axe`, manual checks, or smoke checks, as listed in the traceability table.

**Property testing libraries.** Python: `hypothesis`. JavaScript: `fast-check`. Neither is written by hand.

**Generators** (in `tests/property/strategies.py`): routines with sleep after midnight, medicines with random ingredient sets and strengths, regimen specs, OCR text with injected or fabricated values, file bytes with mismatched extensions, dose-event sequences, and rule sets.

**Test doubles.** A scripted `FakeLLMProvider` and `FakeSearchProvider` are registered only from `tests/`. The production registries do not contain them, so no production code path can return fabricated AI output.

**Provider contract tests.** One parametrised suite runs against every registered LLM provider and preset (`openai`, `groq`, `gemini`, `openai_compatible`) using `httpx.MockTransport`. It checks the request URL, authorisation header, model name, message layout, and `response_format` for each JSON mode, the parsing of a normal response, and the mapping of 401, 429, 5xx, timeout, and 400-with-`response_format` to gateway errors. A second test switches `LLM_PROVIDER` between registered names and checks that the Extraction_Service, Medicine_Lookup_Service, and Vernacular_Assistant run unchanged (Req 29.9). The import-boundary tests described in the architecture section cover Req 29.8.

## Requirements Traceability

| Requirement | Design sections |
|-------------|-----------------|
| 1 Patient Profile | Profile Service; `patient_profile`; Frontend profile page |
| 2 Prescription Upload | Upload Service; REST API; Upload page |
| 3 OCR | OCR Engine |
| 4 AI Extraction | LLM Gateway; Extraction Service |
| 5 Review and Correction | Item Field Model and Review; Review page |
| 6 Knowledge Base | Medicine Knowledge Base; knowledge tables |
| 7 Ingredient Resolution | Resolver; Safety Engine (mismatch, unidentified) |
| 8 Product Detail Enrichment | Lookup Service; Safety Engine; Review page |
| 9 Pack Scan | Pack Scan; Upload Service; Extraction Service |
| 10 Duplicates | Safety Engine (duplicate, exposure, dose limit) |
| 11 Interactions | Safety Engine (interaction) |
| 12 Dosage Safety | Regimen Parser; Safety Engine |
| 13 Therapeutic Window | Safety Engine (monitoring); Medicines endpoint |
| 14 Allergy and Condition | Safety Engine (allergy, condition) |
| 15 Guardrails | Safety Engine purity; Safety page; API surface (no mutation endpoints) |
| 16 Issue Tracking | Safety Service; `issue_review`; Scheduler conflicts |
| 17 Vernacular Assistant | Vernacular Assistant; phrase files |
| 18 Localisation | Frontend i18n; Language Settings page |
| 19 Schedule Generation | Scheduler; Reminder Service (event creation) |
| 20 Conflicts | Scheduler conflicts |
| 21 Timeline | Scheduler slots; Schedule page |
| 22 Reminders | Reminder Service; `useReminders` |
| 23 History | `dose_event`, `dose_event_log`; History page |
| 24 Dashboard | Dashboard Service; Dashboard page |
| 25 Accessible UI | Frontend layout and accessibility |
| 26 Error Handling | Error Handling; OCR and LLM timeouts |
| 27 Privacy and Security | Configuration; Upload Service; logging; consent; deletion cascade |
| 28 Demo Data | `app/data/demo`; `samples/`; Landing and footer disclaimers |
| 29 Architecture and API | Layering and module boundaries; LLM Gateway and Search Gateway; REST API; health endpoint |
| 30 Documentation | `docs/` (including `llm-providers.md`) and README in the folder structure |

## Correctness Properties

A property is a statement that must hold for all valid inputs. Each property below maps to exactly one property-based test. Backend properties use Hypothesis, and the one frontend property uses fast-check. Every test runs at least 100 generated cases and carries the tag `Feature: medisaathi-medication-clarity, Property N: <title>`. Properties 1 to 27 and 29 to 42 run in the backend. Property 28 runs in the frontend.

### Property 1: Profile validation and persistence

*For any* profile input, validation accepts it exactly when all required fields are present, the age is an integer from 0 to 120, and the breakfast, lunch, and dinner times are in increasing order by minutes after the wake-up time within the waking period (including a sleep time after midnight). On rejection, the reported field names equal exactly the set of failing fields. *For any* accepted profile, storing it and reading it back returns equal field values.

**Validates: Requirements 1.2, 1.3, 1.4, 1.5**

### Property 2: File type detection by content

*For any* byte sequence and any file name, the detected type is JPEG, PNG, or PDF exactly when the leading bytes match that signature, whatever the file extension is. *For any* batch of files, the accepted files are exactly those with a supported signature that are within the limits, and the outcome for each file does not depend on the other files in the batch.

**Validates: Requirements 2.1, 2.3**

### Property 3: Extraction pipeline gating

*For any* OCR result with fewer than 10 non-whitespace characters in total, the Prescription ends in the manual-entry state and the LLM is called zero times. *For any* LLM response that does not match the item schema, no Prescription_Item is stored.

**Validates: Requirements 3.5, 4.3**

### Property 4: Grounding of extracted values

*For any* source text and any candidate field values coming from prescription extraction, Pack_Scan extraction, or web lookup, after grounding every retained non-empty value is approximately present in the source text and its stored snippet is present in the source text. Every value not found in the source text is empty and marked as an Uncertain_Field (extraction and Pack_Scan) or removed (web lookup). Every field with confidence below the threshold is an Uncertain_Field. An active ingredient that the text does not state is never retained.

**Validates: Requirements 4.5, 4.6, 4.7, 4.8, 4.9, 8.7, 8.8, 9.4**

### Property 5: Review edits and acceptance gating

*For any* sequence of edits to a field, the stored original value equals the first extracted value and the field is marked user-verified. *For any* Prescription_Item, acceptance is allowed exactly when the medicine name is not empty and every Uncertain_Field has been edited or confirmed. When acceptance is blocked, the reported fields equal exactly the offending fields.

**Validates: Requirements 5.3, 5.5, 5.6**

### Property 6: Inactive medicines are ignored

*For any* set of active medicines and any set of added inactive medicines, the Safety_Findings and the proposed schedule are identical to those computed without the inactive medicines.

**Validates: Requirements 5.8**

### Property 7: Knowledge base seed validation and idempotence

*For any* collection of seed records, the loader keeps exactly the records that pass validation (including a source reference and a review status), skips the others without affecting the valid ones, and loading the same collection twice leaves the same stored state as loading it once.

**Validates: Requirements 6.3, 6.8, 6.9**

### Property 8: Medicine name matching

*For any* knowledge base and any stored brand or generic name, every variation of that name in case, spacing, or punctuation resolves to the same record with match type exact. *For any* name that has no exact match, the result contains no linked record and contains only ranked candidates.

**Validates: Requirements 7.1, 7.2, 7.3**

### Property 9: Ingredient canonicalisation

*For any* ingredient name, canonicalising it twice gives the same result as canonicalising it once. *For any* listed synonym, the result is its canonical ingredient. *For any* name that matches no canonical name or synonym, the name is returned unchanged and marked unmapped.

**Validates: Requirements 7.8, 7.9**

### Property 10: Outbound data minimisation

*For any* Patient_Profile and any Prescription_Item, none of the profile field values appears in the payloads built for extraction, translation, web search, or web page extraction, and the web search payload contains exactly the medicine name, manufacturer, and dosage form.

**Validates: Requirements 8.5, 27.4, 27.5, 27.6**

### Property 11: Trusted domain restriction

*For any* list of search results and any Trusted_Source_List, the retained results are exactly those whose host equals a listed domain or is a subdomain of a listed domain.

**Validates: Requirements 8.6**

### Property 12: Enrichment isolation

*For any* Prescription_Item and any Enrichment_Suggestion or Pack_Scan extraction that the User applies, every Regimen_Detail field of the item is unchanged and every Medicine_Knowledge_Base row is unchanged.

**Validates: Requirements 8.9, 8.10, 9.5**

### Property 13: Pack mismatch confirmation

*For any* medicine name read from a Pack_Scan and any Prescription_Item name, applying the Pack_Scan values without explicit confirmation succeeds exactly when the name similarity is at or above the threshold.

**Validates: Requirements 9.7**

### Property 14: Product mismatch and unmapped ingredient findings

*For any* medicine, a product-mismatch Safety_Finding exists exactly when the strength or ingredient written on the prescription differs from the confirmed value, and the finding shows both values. *For any* medicine with an unmapped ingredient, a Verification_Required Safety_Finding exists that states that interaction and dose-limit checks are incomplete for that ingredient.

**Validates: Requirements 7.5, 8.17, 8.18**

### Property 15: Duplicate ingredient detection

*For any* set of active medicines, whatever their prescriptions and brands and whether their ingredients are mapped or unmapped, the duplicate-ingredient findings correspond one to one with the ingredients (canonical, or normalised text when unmapped) that appear in two or more medicines, and each finding lists exactly those medicines.

**Validates: Requirements 7.7, 10.1, 10.2, 10.8**

### Property 16: Cumulative exposure calculation

*For any* group of medicines with complete data and compatible units, the Cumulative_Daily_Exposure equals the reference sum of ingredient strength in mg times daily units. The result is unchanged when the medicines are reordered, and it is multiplied by k when every daily unit count is multiplied by k. *For any* group with a missing value or irreconcilable units, the result is "not calculated" with a reason and the finding is marked Verification_Required.

**Validates: Requirements 10.3, 10.4**

### Property 17: Dose-limit evaluation

*For any* exposure total, dose-limit rule, and age, a High_Priority finding exists exactly when the age is inside the rule's age band and the total is strictly greater than the limit. When rules exist for the ingredient but none matches the age, a check-not-performed Information finding exists and no limit finding exists.

**Validates: Requirements 10.5, 12.3, 12.4**

### Property 18: Interaction detection

*For any* set of active medicines and any rule set, the interaction findings correspond exactly to the rules whose two ingredient or class references are both present, whatever the order of the pair. The severity, explanation, and source of each finding equal those of its rule.

**Validates: Requirements 11.1, 11.2, 11.3**

### Property 19: Missing, ambiguous, and conflicting information

*For any* medicine, the missing-information finding lists exactly those of strength, dose quantity, frequency, and duration that are missing. A medicine whose frequency is unknown or as-needed has an ambiguous-information finding and is excluded from Cumulative_Daily_Exposure. *For any* knowledge base record that appears in two prescriptions, a prescription-conflict finding exists exactly when the regimens differ.

**Validates: Requirements 12.1, 12.2, 12.5**

### Property 20: Monitoring findings

*For any* set of active medicines, a monitoring finding exists for exactly those medicines that contain an ingredient flagged as a narrow therapeutic window, and it is marked Verification_Required exactly when neither the monitoring note nor the special instructions contain a keyword from the rule.

**Validates: Requirements 13.1, 13.2**

### Property 21: Allergy and condition matching

*For any* allergy list, condition list, and set of active medicines, an allergy finding exists exactly when a normalised allergy (singular and plural forms treated alike) equals the brand name, a canonical ingredient, a synonym, or a class of an active medicine. The unchecked-allergy list equals the allergies that match no knowledge base term. A condition-caution finding exists exactly when a rule links an ingredient or class to a condition term that matches a normalised condition.

**Validates: Requirements 14.1, 14.2, 14.3**

### Property 22: Safety determinism and purity

*For any* inputs, analysing any permutation of the medicines returns identical findings, the inputs are unchanged after the analysis, and every finding contains its type, Severity_Level, involved medicines, rule source reference, and Dataset_Label.

**Validates: Requirements 12.6, 15.1, 15.3**

### Property 23: Issue review persistence

*For any* finding with a stored review and any recomputation, the Reviewed state is kept exactly when a finding with the same identity exists and its inputs hash equals the stored one. Otherwise the issue is Open.

**Validates: Requirements 16.4, 16.5**

### Property 24: Finding ordering and indicator derivation

*For any* list of findings, the ordered list never has a lower Severity_Level before a higher one. The derived indicator is `high_priority` for severity high, otherwise `verification_required` when the flag is set, otherwise the severity name, and it is always one of the four indicators.

**Validates: Requirements 16.6, 24.7**

### Property 25: Phrase rendering totality and Marwari fallback

*For any* phrase key and any of the three languages, rendering returns non-empty text. Rendering in English or Hindi never sets the fallback flag. *For any* phrase key missing in Marwari, rendering in Marwari returns the Hindi text with the fallback flag set.

**Validates: Requirements 17.1, 17.2, 17.5**

### Property 26: Dose and number preservation

*For any* stored dose text, strength, and numbers, the rendered instruction in English, Hindi, or Marwari contains each of them exactly as stored.

**Validates: Requirements 17.4**

### Property 27: Translation numeric guard

*For any* source text and translated output, the translation is accepted exactly when every digit sequence of the source appears in the output. Otherwise the original text is shown with a notice.

**Validates: Requirements 17.7**

### Property 28: Interface text fallback

*For any* English dictionary and any Hindi dictionary that contains a subset of the English keys, looking up a key in Hindi returns the Hindi text when present and the English text when the Hindi text is missing, and never returns the key itself for a key that exists in English.

**Validates: Requirements 18.4**

### Property 29: Regimen parsing round trip and totality

*For any* valid frequency specification, formatting it to its canonical text and parsing the text gives back an equal specification. *For any* input string, the parser returns a result without raising an error and returns "unknown" for text it does not recognise.

**Validates: Requirements 12.2, 19.1**

### Property 30: Schedule placement invariants

*For any* valid routine and set of active medicines, every Dose_Entry has exactly one Schedule_Slot and one clock time inside the Waking_Period, and records a basis. Explicit times appear exactly as stated. Meal-related doses sit at the meal time plus the documented offset. Count-only frequencies sit at the documented anchors and are marked assumed. As-needed medicines produce no entries and appear in the as-needed list. Medicines with an unknown frequency produce no entries and appear in the unscheduled list.

**Validates: Requirements 19.2, 19.3, 19.4, 19.5, 19.7, 19.8, 19.9**

### Property 31: Waking-period conflicts and interval handling

*For any* routine and medicine, a Schedule_Conflict is raised exactly when a stated time, an interval-derived time, or a meal-offset time falls outside the Waking_Period, or when the doses required by an interval do not fit inside it. The conflicting dose is not moved and its computed time is reported unchanged. Interval doses that are placed sit at the first dose time plus whole multiples of the interval.

**Validates: Requirements 19.6, 20.1, 20.2, 20.5, 20.7**

### Property 32: Meal-relation and separation conflicts

*For any* pair of Dose_Entries, an incompatible-meal-relations conflict exists exactly when their times differ by less than the tolerance and their relations form an incompatible pair. A separation conflict exists exactly when a separation rule covers their ingredients and the gap is smaller than the rule minimum. No conflict changes any entry time.

**Validates: Requirements 20.3, 20.4, 20.7**

### Property 33: Slot mapping

*For any* routine, the mapping from a clock time without a meal anchor to a Schedule_Slot is defined for every time in the Waking_Period and never moves to an earlier slot as the time increases. Lunch-related doses map to the Afternoon slot.

**Validates: Requirements 21.1, 21.4**

### Property 34: Schedule rotation invariance

*For any* routine and set of medicines, shifting every clock time (wake-up, sleep, meals, and explicit times) by the same number of minutes modulo one day shifts every entry time by that amount and leaves slots, bases, and conflicts unchanged.

**Validates: Requirements 19.2, 20.1**

### Property 35: Dose event creation and due selection

*For any* accepted schedule and date range, exactly one Dose_Event exists for each entry and date, with no duplicates, and on the acceptance day only for times after the acceptance moment. *For any* set of events and any current time, the due list equals exactly the Pending events whose scheduled time is at or before the current time and whose Grace_Window has not ended.

**Validates: Requirements 22.1, 22.2**

### Property 36: Dose status lifecycle

*For any* sequence of user actions and sync calls, the final statuses equal those of a reference state machine. A Pending event past its Grace_Window becomes Missed after a sync, Taken and Skipped events never become Missed, a second sync changes nothing, and every status change adds one log entry with the old and new status.

**Validates: Requirements 22.4, 22.5, 22.6, 22.9, 22.10**

### Property 37: History grouping, filtering, and counts

*For any* set of Dose_Events and any combination of date range, medicine, and status filters, the history equals the reference filtered set grouped by day with the newest day first, and for each day the counts of the four statuses add up to the number of events on that day.

**Validates: Requirements 23.2, 23.3, 23.4**

### Property 38: Dashboard aggregates

*For any* stored state, the active medicine count, prescription count, duplicate and interaction counts by indicator, and Open_Issue count equal the reference values. The Open_Issue count equals open findings plus open conflicts plus Prescription_Items awaiting review. The upcoming list contains at most three Pending events in ascending time order.

**Validates: Requirements 5.9, 24.1, 24.2, 24.3, 24.5**

### Property 39: Profile deletion cascade

*For any* generated data graph for a profile, after the profile is deleted no row that references it and no stored file that belongs to it remains, and the data of every other profile is unchanged.

**Validates: Requirements 27.10**

### Property 40: Log redaction

*For any* patient name, OCR text, and configured secret value placed into a log message, the emitted log text contains none of them.

**Validates: Requirements 27.2, 27.9**

### Property 41: JSON mode selection

*For any* provider capability set, any override value, and whether the request has a schema, the selected JSON mode is the override when one is set, otherwise the strongest mode that the provider supports among strict schema, JSON object, and prompt-only. It is never a mode that the provider does not support, and it is `prompt` when the provider supports neither of the other two.

**Validates: Requirements 29.11**

### Property 42: JSON extraction from wrapped responses

*For any* JSON object, wrapping its serialised text in any combination of Markdown code fences, leading prose, and trailing prose and then extracting the JSON object returns an object equal to the original. *For any* text that contains no JSON object, extraction signals an invalid-JSON error.

**Validates: Requirements 29.12**

## Test Routing for Criteria Without Properties

| Test type | Criteria |
|-----------|----------|
| Example tests (API, component) | 1.1, 1.6, 1.7, 2.2, 2.7, 2.8, 3.4, 3.7, 4.2, 4.4, 5.1, 5.2, 5.4, 6.2, 6.5, 6.10, 7.4, 7.6, 8.1, 8.2, 8.4, 8.11 to 8.15, 9.1, 9.3, 9.6, 9.8, 10.7, 11.4 to 11.6, 13.3, 15.4, 15.5, 16.1 to 16.3, 17.3, 17.9 to 17.12, 18.2, 18.3, 18.5, 18.6, 19.11, 20.6, 21.2, 21.3, 21.5 to 21.7, 22.3, 22.7, 22.11, 23.1, 24.4, 24.6, 24.9, 24.10, 25.2, 25.4, 25.6, 25.8, 25.10, 26.1 to 26.4, 26.6, 27.7, 27.8, 27.11, 28.4, 28.5, 28.7, 29.7, 29.9 |
| Edge-case tests | 2.4 (10 MB boundary), 2.5 (10-page boundary), 2.6 (corrupted file), 3.6 (OCR missing), 4.10 (LLM unavailable), 8.16 (search unavailable), 9.9 (unreadable pack), 17.8 (translation outage), 24.8 (not yet checked), 26.5 (60-second timeout), 29.10 (unregistered LLM provider name) |
| Integration tests | 1.8, 3.1 to 3.3, 4.1, 5.7, 8.3, 9.2, 15.8, 17.6, 19.1, 19.10, 23.5, 25.7, 28.1, 28.3 |
| Smoke tests | 6.1, 6.4, 6.6, 6.7, 10.6, 15.2, 15.6, 15.7, 18.1, 22.8, 25.1, 25.3, 25.5, 25.9, 27.1, 27.3, 28.2, 28.6, 29.1 to 29.6, 29.8, 30.1 to 30.7 |
| Not automatically tested | 13.4 and 17.13 are design constraints enforced by what the code does not contain, reviewed by code inspection |

The smoke tests for 15.6 and 22.8 scan all English and Hindi interface strings and phrase files for forbidden wording such as "safe", "risk-free", and any advice to double a dose. The smoke test for 10.6 scans finding templates for advice to stop or reduce a medicine.
