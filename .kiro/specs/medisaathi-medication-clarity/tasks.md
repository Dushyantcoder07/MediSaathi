# Implementation Plan: MediSaathi – Smart Medication Clarity Assistant

## Overview

Backend: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, SQLite. Frontend: React 18, Vite, Tailwind CSS, JavaScript (JSX). The project folders already exist (empty, with `.gitkeep` files), so tasks fill them in. Tests marked with `*` are optional and can be skipped for a faster MVP. Property tests use Hypothesis (backend) and fast-check (frontend) with at least 100 cases each.

## Tasks

- [x] 1. Set up project tooling and configuration
  - [x] 1.1 Create the backend project files and application shell
    - Add `backend/requirements.txt` (FastAPI, uvicorn, Pydantic v2, SQLAlchemy 2.x, httpx, rapidfuzz, PyMuPDF, Pillow, pytesseract, python-multipart, tzdata, pytest, hypothesis) and `backend/pyproject.toml` with pytest settings
    - Implement `config.py` (all settings from environment variables, including the provider-specific LLM variables, search, OCR, limits, grace window, timezone), `database.py` (engine, session, `create_all`), `errors.py` (error codes, one JSON error shape, handlers for validation errors, 404, and unexpected errors with an error ID), and `main.py` (app factory, CORS limited to `CORS_ORIGINS`, `/api/v1` router, OpenAPI)
    - Implement `logging_config.py` with a redacting filter that removes patient names, OCR text, file names, and secret values from log records
    - Create `backend/.env.example` listing every variable without secrets, and the root `.gitignore` excluding `.env`, `storage/`, `node_modules/`, and caches
    - _Requirements: 26.1, 26.2, 26.6, 27.1, 27.2, 27.3, 27.9, 27.11, 29.1, 29.2, 29.3_
  - [x] 1.2 Create the frontend project files
    - Add `package.json` (React, React Router, TanStack Query, lucide-react, recharts, `@fontsource/noto-sans-devanagari`, Vitest, React Testing Library, fast-check, vitest-axe), `vite.config.js`, `postcss.config.js`, `index.html`, and `frontend/.env.example` with `VITE_API_BASE_URL`
    - Configure `tailwind.config.js` with an 18 px root size, colour tokens for the four indicators that meet 4.5:1 contrast, a visible focus ring style, and 48 px minimum control sizes
    - Implement the fetch client in `src/api/` that reads the base URL from the environment variable and maps network failures to a "service not reachable" error
    - _Requirements: 25.3, 25.4, 25.5, 25.8, 26.3, 29.6_
  - [ ]\* 1.3 Write property test for log redaction
    - **Property 40: Log redaction**
    - **Validates: Requirements 27.2, 27.9**

- [x] 2. Build the regimen parser and shared core data classes
  - [x] 2.1 Implement the `app/regimen` package
    - Implement `parse_frequency` (patterns such as `1-0-1`, `OD`, `BD`, `TDS`, `QID`, `HS`, `SOS`, `twice daily`, `every N hours`, explicit clock times, common Hindi phrases), `parse_dose_quantity` (fractions, `½`, decimals, `ml`), `parse_duration` (days, weeks, months, ongoing), `parse_meal_relation`, `format_frequency`, and `daily_units`
    - Every function returns an "unknown" result for unrecognised text and never raises
    - _Requirements: 12.2, 19.1, 19.3, 19.5, 19.6, 19.7_
  - [ ]\* 2.2 Write property test for regimen parsing
    - **Property 29: Regimen parsing round trip and totality**
    - **Validates: Requirements 12.2, 19.1**
  - [x] 2.3 Define the frozen data classes for the pure cores
    - `PatientFacts`, `MedicineFacts`, `IngredientFact`, `KnowledgeSnapshot`, `RoutineTimes`, `RegimenFacts`, and the finding and schedule result types, all immutable and hashable
    - _Requirements: 12.6, 15.1, 15.3_

- [x] 3. Create database models and schemas
  - [x] 3.1 Implement the application ORM models
    - Tables: `patient_profile`, `prescription`, `prescription_item`, `pack_scan`, `enrichment_suggestion`, `lookup_cache`, `confirmed_medicine`, `medicine_ingredient`, `safety_run`, `issue_review`, `daily_schedule`, `dose_entry`, `dose_event`, `dose_event_log`, `translation_cache`
    - Foreign keys use `ON DELETE CASCADE` from the profile down
    - _Requirements: 23.1, 27.10, 29.3_
  - [x] 3.2 Implement the knowledge base ORM models
    - Tables: `kb_dataset`, `kb_ingredient` (with synonyms, classes, narrow-window flag), `kb_medicine`, `kb_medicine_ingredient`, `kb_interaction_rule`, `kb_dose_limit_rule`, `kb_monitoring_rule`, `kb_condition_rule`, `kb_separation_rule`, each with source and review status
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_
  - [x] 3.3 Implement the Pydantic schemas
    - Request and response schemas for every endpoint group, the `FieldValue` model (value, provenance, original value, uncertain, confirmed, snippet, source URL, retrieval date), the LLM output schemas for prescription items, pack scans, and web product details, and the unified error body
    - _Requirements: 4.2, 4.3, 5.3, 9.3, 29.2_

- [ ] 4. Implement the Medicine Knowledge Base
  - [~] 4.1 Implement seed file models and the loader
    - Validate each record with Pydantic, require a source and review status, skip invalid records and log their IDs only, make loading idempotent, seed when the tables are empty at startup, and add a reload command
    - Store the dataset name, version, and `Dataset_Label` ("… – demonstration data")
    - _Requirements: 6.3, 6.7, 6.8, 6.9, 6.10_
  - [~] 4.2 Author the demonstration dataset files in `app/data/kb/`
    - Write `dataset.json`, `ingredients.json` (with synonyms and classes), `medicines.json`, `interactions.json`, `dose_limits.json`, `monitoring.json`, `condition_cautions.json`, `separations.json`
    - Include only facts that can be traced to a cited public source; leave a field empty rather than guess. Set `review_status` to `demonstration_unreviewed`
    - Cover the demo scenarios: two brands sharing one ingredient, one combination medicine, one documented interaction, one narrow-therapeutic-window ingredient with monitoring keywords, one dose limit with age bands, one separation rule, one condition caution, and at least one medicine with a sourced indication
    - _Requirements: 6.2, 6.3, 6.4, 6.5, 6.6, 28.3_
  - [~] 4.3 Implement the knowledge base endpoints
    - `GET /kb/meta` (dataset label and version) and `GET /kb/medicines?q=` (search by name for autocomplete)
    - _Requirements: 6.10, 28.4_
  - [ ]\* 4.4 Write property test for seed validation and idempotence
    - **Property 7: Knowledge base seed validation and idempotence**
    - **Validates: Requirements 6.3, 6.8, 6.9**

- [ ] 5. Implement the Resolver
  - [~] 5.1 Implement name normalisation, matching, and canonicalisation
    - `normalize_name`, `match_medicine` (exact match auto-link, fuzzy candidates with score at least 70 and never auto-linked), `canonicalize_ingredient` (synonym map, unmapped kept as written)
    - Service to link a medicine to a knowledge base record, fill `medicine_ingredient` rows with provenance, and endpoints `GET /medicines/{id}/candidates` and `POST /medicines/{id}/link`
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.6, 7.7, 7.8, 7.9_
  - [ ]\* 5.2 Write property test for medicine name matching
    - **Property 8: Medicine name matching**
    - **Validates: Requirements 7.1, 7.2, 7.3**
  - [ ]\* 5.3 Write property test for ingredient canonicalisation
    - **Property 9: Ingredient canonicalisation**
    - **Validates: Requirements 7.8, 7.9**

- [ ] 6. Implement patient profiles
  - [~] 6.1 Implement profile validation, service, and routes
    - Pure `validate_profile` using minutes after wake-up (sleep after midnight works), field-level plain-language errors, create, read, list, update, delete with stored-file cleanup, and consent endpoints for AI and web lookup
    - After updates to safety-relevant or schedule-relevant fields, call the safety recompute and mark an Accepted schedule Outdated (wired in tasks 14.5 and 16.4)
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 8.4, 26.6, 27.7, 27.10_
  - [ ]\* 6.2 Write property test for profile validation and persistence
    - **Property 1: Profile validation and persistence**
    - **Validates: Requirements 1.2, 1.3, 1.4, 1.5**

- [~] 7. Checkpoint - core, knowledge base, resolver, and profiles
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 8. Implement upload and OCR
  - [~] 8.1 Implement the upload service and routes
    - Content-signature detection, 10 MB limit, 10 files per request, 10-page PDF limit, per-file accepted or rejected results with plain reasons, random-name storage in a private folder, manual prescription creation, delete, and retry endpoints
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.8, 27.8_
  - [x] 8.2 Implement the OCR engine
    - `OcrEngine` interface and registry selected by `OCR_ENGINE`, Tesseract engine (grayscale and contrast, language fallback from `eng+hin` to `eng`, timeout), PyMuPDF text layer first and page rendering for scanned pages, confidence values, `OcrUnavailable` error, and the page-preview PNG endpoint
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.6, 3.7_
  - [ ]\* 8.3 Write property test for file type detection
    - **Property 2: File type detection by content**
    - **Validates: Requirements 2.1, 2.3**
  - [ ]\* 8.4 Write edge-case tests for uploads and OCR
    - Exactly 10 MB and one byte over, exactly 10 pages and 11 pages, corrupted file with a valid signature, and OCR engine missing
    - _Requirements: 2.4, 2.5, 2.6, 3.6_

- [ ] 9. Implement the LLM Gateway and Search Gateway
  - [x] 9.1 Implement `app/llm_gateway`
    - Types, `LLMProvider` interface, registry, presets (`openai`, `groq`, `gemini`, `openai_compatible`) with default base URLs and declared capabilities, the OpenAI-compatible HTTP adapter, `choose_json_mode`, `extract_json`, single downgrade on a 400 about `response_format`, error mapping (`LLMNotConfigured`, `LLMAuthError`, `LLMRateLimited`, `LLMUnavailable`, `LLMInvalidJson`), and `get_gateway()` reading provider-specific environment variables
    - Log only purpose, provider, model, status, latency, and token counts; never prompts or responses
    - Add `providers/README.md` describing how to add a native adapter
    - _Requirements: 4.10, 27.1, 29.8, 29.9, 29.10, 29.11, 29.12_
  - [x] 9.2 Implement `app/search_gateway`
    - Types, `SearchProvider` interface, registry, and the Tavily adapter that passes `include_domains` and returns text content per hit; map timeouts and errors to a single unavailable error
    - _Requirements: 8.3, 8.6, 8.16, 29.8_
  - [~] 9.3 Implement the health endpoint and startup checks
    - Report OCR availability and languages, LLM configured, active provider and model, registered providers, web lookup configured, search provider, knowledge base loaded, and dataset label, without returning keys
    - At startup, log the registered provider names when `LLM_PROVIDER` is not registered and continue to start
    - _Requirements: 29.7, 29.10_
  - [ ]\* 9.4 Write property test for JSON mode selection
    - **Property 41: JSON mode selection**
    - **Validates: Requirements 29.11**
  - [ ]\* 9.5 Write property test for JSON extraction
    - **Property 42: JSON extraction from wrapped responses**
    - **Validates: Requirements 29.12**
  - [ ]\* 9.6 Write provider contract and switching tests
    - One parametrised suite over `openai`, `groq`, `gemini`, and `openai_compatible` using `httpx.MockTransport` for request shape, response parsing, and error mapping; a test that switches `LLM_PROVIDER` and runs the caller flows unchanged; a test for an unregistered provider name
    - _Requirements: 29.9, 29.10_

- [ ] 10. Implement AI extraction
  - [~] 10.1 Implement the extraction module
    - Prompts that treat OCR text as data, JSON schemas, the shared grounding function (normalised approximate matching with threshold 80), uncertainty marking from grounding, confidence below 0.6, and missing snippets, regimen post-processing through `app/regimen`, and a single retry on schema error or invalid JSON
    - Send only OCR text to the gateway; never profile fields
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 27.4_
  - [~] 10.2 Implement the prescription processing pipeline and status routes
    - Background task: OCR, short-text gate (fewer than 10 characters goes to manual entry), extraction, item creation, status updates (`uploaded`, `reading_text`, `extracting`, `needs_review`, `needs_manual_entry`, `failed`), 60-second timeouts, duplicate-submission protection, and plain error mapping
    - _Requirements: 2.7, 3.5, 4.10, 26.4, 26.5_
  - [ ]\* 10.3 Write property test for pipeline gating
    - **Property 3: Extraction pipeline gating**
    - **Validates: Requirements 3.5, 4.3**
  - [ ]\* 10.4 Write property test for grounding
    - **Property 4: Grounding of extracted values**
    - **Validates: Requirements 4.5, 4.6, 4.7, 4.8, 4.9, 8.7, 8.8, 9.4**
  - [ ]\* 10.5 Write example tests for extraction
    - Retry once then fail, retry once then succeed, LLM not configured, 60-second timeout with a slow fake engine
    - _Requirements: 4.4, 4.10, 26.5_

- [ ] 11. Implement review and confirmed medicines
  - [~] 11.1 Implement item editing, acceptance, and medicine routes
    - `PATCH /items/{id}` (edit or confirm a field, keep the original value), add and delete items, pure `can_accept`, `POST /items/{id}/accept` creating a Confirmed_Medicine with parsed regimen and resolver output, `PATCH /medicines/{id}` (monitoring note, active flag, regimen fields), medicine list and delete
    - Cancel future Pending dose events when a medicine becomes inactive or is deleted
    - _Requirements: 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 13.3, 23.5_
  - [ ]\* 11.2 Write property test for review edits and acceptance gating
    - **Property 5: Review edits and acceptance gating**
    - **Validates: Requirements 5.3, 5.5, 5.6**

- [ ] 12. Implement product detail enrichment
  - [~] 12.1 Implement knowledge base suggestions and applying a suggestion
    - Knowledge base search by name, manufacturer, and dosage form with scoring, `POST /items/{id}/lookup`, `POST /items/{id}/suggestions/{sid}/apply` writing Product_Details with provenance and keeping the item in review, store prescription-stated strength and ingredient in `rx_stated`
    - _Requirements: 8.1, 8.2, 8.11, 8.12, 8.13, 8.14, 8.15_
  - [~] 12.2 Implement the web lookup
    - `build_search_query` (name, manufacturer, form only), lookup cache with TTL, `trusted_sources.json` starter list with tiers, domain filtering after the response, LLM product-detail extraction through the gateway with grounding, scoring and merging of equal suggestions, consent check, `POST /items/{id}/lookup/web`, and `LookupUnavailable` handling
    - Never write to knowledge base tables and never return regimen fields
    - _Requirements: 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9, 8.10, 8.16, 27.6_
  - [~] 12.3 Implement pack scan upload, extraction, and apply
    - Pack image upload (JPEG and PNG, same limits), OCR and pack-schema extraction through the gateway, name similarity check with `confirm_mismatch`, `POST /pack-scans/{id}/apply` with per-value confirmation and provenance `Pack_Scan`, `pack_unreadable` handling
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.7, 9.8, 9.9_
  - [ ]\* 12.4 Write property test for trusted domain restriction
    - **Property 11: Trusted domain restriction**
    - **Validates: Requirements 8.6**
  - [ ]\* 12.5 Write property test for enrichment isolation
    - **Property 12: Enrichment isolation**
    - **Validates: Requirements 8.9, 8.10, 9.5**
  - [ ]\* 12.6 Write property test for pack mismatch confirmation
    - **Property 13: Pack mismatch confirmation**
    - **Validates: Requirements 9.7**

- [~] 13. Checkpoint - ingestion and enrichment flow
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 14. Implement the Safety Engine
  - [x] 14.1 Implement exposure calculation and duplicate detection
    - Unit normalisation (mcg, mg, g; per-unit and per-ml strength bases), `Decimal` sums, not-calculated results with reason codes, duplicate groups by canonical ingredient or normalised text for unmapped names
    - _Requirements: 7.7, 10.1, 10.2, 10.3, 10.4, 10.6, 10.8_
  - [x] 14.2 Implement interaction, dose-limit, monitoring, allergy, and condition checks
    - Pair lookup by ingredient or class with severity, explanation, and source copied from the rule; dose-limit check with age bands and the check-not-performed finding; monitoring findings with keyword check; allergy matching with normalisation and unchecked list; condition cautions
    - _Requirements: 10.5, 11.1, 11.2, 11.3, 11.4, 11.5, 12.3, 12.4, 13.1, 13.2, 13.4, 14.1, 14.2, 14.3_
  - [x] 14.3 Implement information-quality checks and coverage
    - Missing information, ambiguous information (unknown or as-needed frequency), prescription conflict, product mismatch, unidentified medicine, unmapped ingredient findings, and the coverage summary
    - _Requirements: 7.4, 7.5, 8.17, 8.18, 12.1, 12.2, 12.5_
  - [x] 14.4 Implement the analysis entry point and finding model
    - `analyze` that sorts inputs, calls all checks, assigns fingerprints and inputs hashes, derives the indicator, orders findings by severity, attaches dataset label and source, and never changes its inputs
    - _Requirements: 12.6, 15.1, 15.2, 15.3, 16.6, 24.7_
  - [x] 14.5 Implement the safety service, routes, and recompute triggers
    - Build facts from the database, store `safety_run`, apply stored review state only when the inputs hash matches, `POST /profiles/{pid}/safety/analyze`, `GET /profiles/{pid}/safety`, review and reopen endpoints, and wire recomputation into profile updates and medicine create, edit, deactivate, and delete
    - Expose no endpoint that changes a medicine because of a finding
    - _Requirements: 1.8, 5.8, 15.7, 15.8, 16.1, 16.2, 16.4, 16.5_
  - [ ]\* 14.6 Write property test for product mismatch and unmapped findings
    - **Property 14: Product mismatch and unmapped ingredient findings**
    - **Validates: Requirements 7.5, 8.17, 8.18**
  - [ ]\* 14.7 Write property test for duplicate detection
    - **Property 15: Duplicate ingredient detection**
    - **Validates: Requirements 7.7, 10.1, 10.2, 10.8**
  - [ ]\* 14.8 Write property test for cumulative exposure
    - **Property 16: Cumulative exposure calculation**
    - **Validates: Requirements 10.3, 10.4**
  - [ ]\* 14.9 Write property test for dose-limit evaluation
    - **Property 17: Dose-limit evaluation**
    - **Validates: Requirements 10.5, 12.3, 12.4**
  - [ ]\* 14.10 Write property test for interaction detection
    - **Property 18: Interaction detection**
    - **Validates: Requirements 11.1, 11.2, 11.3**
  - [ ]\* 14.11 Write property test for missing, ambiguous, and conflicting information
    - **Property 19: Missing, ambiguous, and conflicting information**
    - **Validates: Requirements 12.1, 12.2, 12.5**
  - [ ]\* 14.12 Write property test for monitoring findings
    - **Property 20: Monitoring findings**
    - **Validates: Requirements 13.1, 13.2**
  - [ ]\* 14.13 Write property test for allergy and condition matching
    - **Property 21: Allergy and condition matching**
    - **Validates: Requirements 14.1, 14.2, 14.3**
  - [ ]\* 14.14 Write property test for safety determinism and purity
    - **Property 22: Safety determinism and purity**
    - **Validates: Requirements 12.6, 15.1, 15.3**
  - [ ]\* 14.15 Write property test for issue review persistence
    - **Property 23: Issue review persistence**
    - **Validates: Requirements 16.4, 16.5**
  - [ ]\* 14.16 Write property test for ordering and indicator derivation
    - **Property 24: Finding ordering and indicator derivation**
    - **Validates: Requirements 16.6, 24.7**

- [x] 15. Checkpoint - safety engine
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 16. Implement the Scheduler
  - [x] 16.1 Implement the time model, defaults, and slot mapping
    - Minutes relative to wake-up, `SchedulerConfig` defaults (offsets, tolerance, windows), slot windows, meal-anchored slot rules including lunch in Afternoon
    - _Requirements: 19.2, 19.4, 21.1, 21.4_
  - [x] 16.2 Implement schedule proposal
    - Patterns, explicit times, interval doses, count-only frequency mapping labelled assumed, meal offsets, as-needed list, unscheduled list with reasons, assumptions list, basis per entry, doses outside the waking period excluded and reported in the conflict
    - _Requirements: 19.1, 19.2, 19.3, 19.4, 19.5, 19.6, 19.7, 19.8, 19.9_
  - [x] 16.3 Implement conflict detection
    - Outside waking period, incompatible meal relations within the tolerance, separation rule gap, interval does not fit; conflicts never change a time and carry plain-language keys
    - _Requirements: 20.1, 20.2, 20.3, 20.4, 20.5, 20.7_
  - [x] 16.4 Implement the schedule service and routes
    - `POST /profiles/{pid}/schedule/propose`, `GET /profiles/{pid}/schedule`, `POST /schedule/{id}/accept` (supersede the previous schedule, cancel its future Pending events, create new events), Outdated marking that keeps the schedule in effect, and conflict review state shared with issue tracking
    - _Requirements: 1.8, 16.1, 16.2, 19.1, 19.10, 19.11, 20.6_
  - [ ]\* 16.5 Write property test for schedule placement
    - **Property 30: Schedule placement invariants**
    - **Validates: Requirements 19.2, 19.3, 19.4, 19.5, 19.7, 19.8, 19.9**
  - [ ]\* 16.6 Write property test for waking-period conflicts and intervals
    - **Property 31: Waking-period conflicts and interval handling**
    - **Validates: Requirements 19.6, 20.1, 20.2, 20.5, 20.7**
  - [ ]\* 16.7 Write property test for relation and separation conflicts
    - **Property 32: Meal-relation and separation conflicts**
    - **Validates: Requirements 20.3, 20.4, 20.7**
  - [ ]\* 16.8 Write property test for slot mapping
    - **Property 33: Slot mapping**
    - **Validates: Requirements 21.1, 21.4**
  - [ ]\* 16.9 Write property test for schedule rotation invariance
    - **Property 34: Schedule rotation invariance**
    - **Validates: Requirements 19.2, 20.1**
  - [ ]\* 16.10 Write property test for inactive medicines
    - **Property 6: Inactive medicines are ignored**
    - **Validates: Requirements 5.8**

- [ ] 17. Implement reminders, dose tracking, and history
  - [x] 17.1 Implement the reminder service and routes
    - Event creation (unique per entry and date, today only after the acceptance moment, rolling extension on app open, duration from start date), `sync` for Missed status, `set_status` with undo rules and the change log, due list, `GET /profiles/{pid}/doses` with filters and day grouping and counts, retention after deactivation
    - _Requirements: 22.1, 22.2, 22.4, 22.5, 22.6, 22.9, 22.10, 23.1, 23.2, 23.3, 23.4, 23.5_
  - [ ]\* 17.2 Write property test for event creation and due selection
    - **Property 35: Dose event creation and due selection**
    - **Validates: Requirements 22.1, 22.2**
  - [ ]\* 17.3 Write property test for the dose status lifecycle
    - **Property 36: Dose status lifecycle**
    - **Validates: Requirements 22.4, 22.5, 22.6, 22.9, 22.10**
  - [ ]\* 17.4 Write property test for history grouping, filtering, and counts
    - **Property 37: History grouping, filtering, and counts**
    - **Validates: Requirements 23.2, 23.3, 23.4**

- [ ] 18. Implement the Vernacular Assistant
  - [x] 18.1 Write the phrase files
    - `en.json`, `hi.json`, and `mwr.json` with keys for meal relations (including the four required Hindi phrases), slots, frequency labels, finding titles, Verification_Notice, missed-dose guidance without any advice to double a dose, general warnings, "if unclear" guidance, and the disclaimer; mark every Marwari entry `reviewed: false`
    - Avoid wording that calls any regimen safe or risk-free
    - _Requirements: 15.6, 17.1, 17.2, 17.3, 22.7, 22.8, 28.6_
  - [x] 18.2 Implement rendering, translation, and routes
    - `render_phrase` with Marwari-to-Hindi fallback flag, instruction cards (when, food, purpose or "not available", warnings, if unclear) with dose, strength, and numbers inserted verbatim, curated Hindi finding text with English explanation fallback, free-text translation through the gateway with the numeric guard, original-text fallback, cache, and `GET /profiles/{pid}/instructions`, `GET /phrases`, and language parameters on safety and schedule responses
    - Send only the instruction text to the gateway
    - Generate no medical text other than prescription data, knowledge base fields, and curated phrases
    - _Requirements: 17.4, 17.5, 17.6, 17.7, 17.8, 17.9, 17.10, 17.11, 17.12, 17.13, 27.5_
  - [ ]\* 18.3 Write property test for phrase rendering
    - **Property 25: Phrase rendering totality and Marwari fallback**
    - **Validates: Requirements 17.1, 17.2, 17.5**
  - [ ]\* 18.4 Write property test for dose and number preservation
    - **Property 26: Dose and number preservation**
    - **Validates: Requirements 17.4**
  - [ ]\* 18.5 Write property test for the translation numeric guard
    - **Property 27: Translation numeric guard**
    - **Validates: Requirements 17.7**
  - [ ]\* 18.6 Write example and smoke tests for phrases
    - The four Hindi meal phrases, key parity between English and Hindi files, and a scan of all phrase and interface strings for forbidden wording about safety and double doses
    - _Requirements: 15.6, 17.3, 18.1, 22.8_

- [ ] 19. Implement the dashboard and demo data
  - [x] 19.1 Implement the dashboard service and route
    - Counts, indicator splits, Open_Issue count including items awaiting review, `not_checked` status, today's events, next three upcoming Pending events, and 7-day status counts
    - _Requirements: 5.9, 24.1, 24.2, 24.3, 24.4, 24.5, 24.6, 24.8_
  - [x] 19.2 Create the demo data and the demo loader
    - Fictional demo profiles, sample prescription items covering every demo scenario (including one item with only name, manufacturer, and timing), synthetic prescription and pack images in `samples/` generated by a script, and `POST /demo/load`
    - _Requirements: 28.1, 28.2, 28.3_
  - [ ]\* 19.3 Write property test for dashboard aggregates
    - **Property 38: Dashboard aggregates**
    - **Validates: Requirements 5.9, 24.1, 24.2, 24.3, 24.5**

- [~] 20. Checkpoint - backend complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 21. Build the frontend foundation
  - [~] 21.1 Implement routing, layout, and shared components
    - Routes for the nine pages, `RequireProfile` redirect, `ProfileContext`, responsive header with bottom navigation on narrow screens and top navigation on wide screens (text labels on every item), footer with the Medical_Disclaimer, skip link, common components (Button, FormField, Modal, ProgressIndicator, ErrorMessage), and the keyed table that maps backend error codes to plain English and Hindi messages
    - _Requirements: 25.1, 25.2, 25.7, 25.8, 25.9, 25.10, 26.3, 28.5_
  - [~] 21.2 Implement i18n and language settings
    - `t()` with Hindi, then English fallback and no raw keys, `en.json` and `hi.json`, `LanguageContext` with separate interface and instruction languages stored per profile, language switcher in the header, `lang` attribute on the document, and the Language Settings page
    - _Requirements: 18.1, 18.2, 18.3, 18.4, 18.5, 18.6_
  - [~] 21.3 Implement the indicator components
    - `SeverityBadge` for Information, Caution, High priority, and Verification required (distinct icon, colour, and text), and `VerificationNotice`
    - _Requirements: 15.4, 24.7, 25.6, 28.7_
  - [ ]\* 21.4 Write property test for interface text fallback
    - **Property 28: Interface text fallback**
    - **Validates: Requirements 18.4**
  - [ ]\* 21.5 Write accessibility tests
    - Axe checks on the layout and indicators, contrast ratio check of the colour token pairs, keyboard focus, and navigation labels
    - _Requirements: 25.2, 25.4, 25.6, 25.8_

- [ ] 22. Build the intake pages
  - [~] 22.1 Implement the Landing and Patient Profile pages
    - Landing with purpose, disclaimer, "Create profile" and "Load demo patient"; profile form with suggested default times, field-level plain error messages, allergies and conditions lists, and profile selection
    - _Requirements: 1.6, 28.1, 28.5_
  - [~] 22.2 Implement the Prescription Upload page
    - Multi-file drop zone, per-file status list with polling and plain rejection reasons, manual-entry button, retry, AI notice dialog that names the provider from the health endpoint and requires acknowledgement
    - _Requirements: 2.7, 2.8, 26.4, 27.7_
  - [~] 22.3 Implement the Extracted Medicines Review page
    - Page images and OCR text beside the item editor, structured regimen controls, uncertain-field markers with icon and text, provenance chips with source links, "Find details" suggestion picker (knowledge base, online lookup with its notice, pack scan with side-by-side confirmation and mismatch warning), accept gating with the list of fields needing attention, monitoring note, inactive toggle, and candidate selection for fuzzy matches
    - _Requirements: 3.7, 5.1, 5.2, 5.4, 5.5, 5.6, 8.1, 8.4, 8.11, 8.14, 8.15, 8.16, 9.6, 9.7, 13.3_

- [ ] 23. Build the analysis, schedule, tracking, and overview pages
  - [~] 23.1 Implement the Medicine Safety Analysis page
    - Open issues first by severity, reviewed issues with date and note, review and reopen actions, Verification_Notice on Caution and High findings, no-findings wording, interaction no-result wording, unchecked allergies, coverage panel, dataset label, and Hindi finding text with the English-explanation notice
    - _Requirements: 10.7, 11.6, 14.3, 15.4, 15.5, 16.3, 16.6, 28.4, 28.5_
  - [~] 23.2 Implement the Daily Schedule page
    - Propose and accept actions, Proposed banner, conflicts above the timeline with Verification_Required indicator, seven-slot timeline hiding empty slots, dose cards with strength, dose, time, and meal relation, tap for basis and instructions, assumed-time labels, unscheduled and as-needed lists, and the "needs review" banner for an Outdated schedule
    - _Requirements: 19.11, 20.6, 21.1, 21.2, 21.3, 21.5, 21.6, 21.7, 28.5_
  - [~] 23.3 Implement reminders and dose actions
    - `useReminders` hook (sync on load, poll every 30 seconds), in-app banner with `aria-live`, browser notification when permitted, Taken and Skipped buttons, undo, missed-dose guidance in the selected language, and the "works only while open" statement
    - _Requirements: 22.2, 22.3, 22.4, 22.5, 22.7, 22.11_
  - [~] 23.4 Implement the Medicine History page
    - Days newest first with Taken, Skipped, Missed, and Pending counts, filters by date range, medicine, and status
    - _Requirements: 23.2, 23.3, 23.4_
  - [~] 23.5 Implement the Dashboard page
    - Stat cards, indicator counts, "not yet checked" state, today's list, upcoming list, Recharts 7-day stacked chart, no-profile prompt, and the disclaimer
    - _Requirements: 24.1, 24.2, 24.3, 24.4, 24.5, 24.6, 24.7, 24.8, 24.9, 24.10_
  - [ ]\* 23.6 Write component tests for the main pages
    - Disabled Accept button with reasons, Verification_Notice rendering, Hindi finding fallback, timeline slot order, Missed guidance text, and redirect without a profile
    - _Requirements: 5.5, 15.4, 17.12, 21.1, 22.7, 25.10_
  - [ ]\* 23.7 Add browser viewport checks
    - Check the main pages at 360 px and 1440 px widths for horizontal scrolling
    - _Requirements: 25.7_

- [~] 24. Checkpoint - frontend complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 25. Integrate, protect privacy, and document
  - [~] 25.1 Write backend integration tests
    - Full flow with fake providers: demo load, upload to review, enrichment, accept, safety, schedule accept, dose tracking, recompute on change, error mapping, and CORS
    - _Requirements: 1.8, 5.7, 15.8, 19.10, 23.5, 26.1, 26.2, 27.11, 28.3_
  - [ ]\* 25.2 Write property test for outbound data minimisation
    - **Property 10: Outbound data minimisation**
    - **Validates: Requirements 8.5, 27.4, 27.5, 27.6**
  - [ ]\* 25.3 Write property test for profile deletion cascade
    - **Property 39: Profile deletion cascade**
    - **Validates: Requirements 27.10**
  - [~] 25.4 Write the documentation
    - README (prerequisites, Tesseract installation on Windows with the Hindi language data, backend and frontend setup, environment variables, run and test commands, demo walkthrough, MVP limitations including handwriting, Medical_Disclaimer), and the files in `docs/`: architecture, API overview, knowledge base format, phrase templates, scheduler rules, web lookup, LLM providers, demo walkthrough, and medical disclaimer in English and Hindi
    - _Requirements: 28.6, 30.1, 30.2, 30.3, 30.4, 30.5, 30.6, 30.7_
  - [ ]\* 25.5 Write smoke tests
    - Import boundaries for safety, scheduling, and the gateways; required documentation files exist; example environment files list every setting; OpenAPI is served; the nine routes exist; the base font size is at least 18 px
    - _Requirements: 15.2, 25.1, 25.3, 27.3, 29.1, 29.4, 29.5, 29.8, 30.1_

- [~] 26. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Each task references the requirement criteria it implements. Property test tasks reference the design property and the criteria it validates.
- The safety, scheduling, regimen, and phrase-rendering cores are pure functions with no database, network, or LLM access. Build and test them before wiring them to services.
- Only the LLM_Gateway and Search_Gateway know about vendors. When adding a provider later, follow `docs/llm-providers.md` and do not change callers.
- Seed data for the knowledge base needs a real public source for every fact. Leave a field empty when no source is available.
- Run the Tesseract-dependent tests only when Tesseract and the `hin` language data are installed.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2"] },
    {
      "id": 1,
      "tasks": [
        "1.3",
        "2.1",
        "2.3",
        "3.1",
        "3.2",
        "3.3",
        "8.2",
        "9.1",
        "9.2",
        "18.1",
        "21.2",
        "21.3"
      ]
    },
    {
      "id": 2,
      "tasks": [
        "2.2",
        "4.1",
        "6.1",
        "9.3",
        "9.4",
        "9.5",
        "10.1",
        "14.1",
        "16.1",
        "18.6",
        "21.1",
        "21.4"
      ]
    },
    {
      "id": 3,
      "tasks": [
        "4.2",
        "4.3",
        "4.4",
        "5.1",
        "6.2",
        "8.1",
        "9.6",
        "10.4",
        "14.2",
        "14.3",
        "14.7",
        "14.8",
        "16.2",
        "16.8",
        "21.5"
      ]
    },
    {
      "id": 4,
      "tasks": [
        "5.2",
        "5.3",
        "8.3",
        "8.4",
        "10.2",
        "14.4",
        "14.6",
        "14.9",
        "14.10",
        "14.11",
        "14.12",
        "14.13",
        "16.3",
        "16.5"
      ]
    },
    {
      "id": 5,
      "tasks": [
        "7",
        "10.3",
        "10.5",
        "11.1",
        "14.14",
        "14.16",
        "16.6",
        "16.7",
        "16.9",
        "16.10"
      ]
    },
    { "id": 6, "tasks": ["11.2", "12.1", "14.5"] },
    { "id": 7, "tasks": ["12.2", "12.3", "14.15", "16.4"] },
    { "id": 8, "tasks": ["12.4", "12.5", "12.6", "15", "17.1", "18.2"] },
    {
      "id": 9,
      "tasks": [
        "13",
        "17.2",
        "17.3",
        "17.4",
        "18.3",
        "18.4",
        "18.5",
        "19.1",
        "19.2"
      ]
    },
    {
      "id": 10,
      "tasks": [
        "19.3",
        "22.1",
        "22.2",
        "22.3",
        "23.1",
        "23.2",
        "23.3",
        "23.4",
        "23.5",
        "25.1",
        "25.2"
      ]
    },
    { "id": 11, "tasks": ["20", "23.6", "23.7", "25.3", "25.4"] },
    { "id": 12, "tasks": ["24", "25.5"] },
    { "id": 13, "tasks": ["26"] }
  ]
}
```
