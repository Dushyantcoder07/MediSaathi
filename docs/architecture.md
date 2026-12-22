# Architecture

MediSaathi follows one rule: **AI reads and explains, deterministic rules decide, and the person confirms.**

## Components

```text
Browser (React, Vite, Tailwind)
  | REST JSON /api/v1
FastAPI application
  +-- API routers: request validation and error mapping
  +-- Services: transactions, orchestration, OCR/LLM/search calls
  +-- Pure cores: safety, scheduling, regimen, resolver, vernacular, reminders
  +-- SQLite through SQLAlchemy
  +-- Private upload folder (random file names)
  +-- LLM Gateway (provider registry)
  +-- Search Gateway (provider registry)
```

## Layers

1. **API layer** (`app/api`): FastAPI routers and dependencies. No business logic.
2. **Service layer** (`app/<module>/service.py`): orchestration, database transactions, and calls to gateways. Services may call pure cores.
3. **Core layer** (`app/<module>/core.py`): pure functions and immutable data classes. The safety, scheduling, regimen, resolver, vernacular, and dose-status cores have no database, network, or LLM access.

Imports point downward only. In particular:

- `app/safety` and `app/scheduling` must not import `app/extraction`, `app/lookup`, `app/llm_gateway`, `app/search_gateway`, or HTTP clients.
- Only `app/llm_gateway`, `app/search_gateway`, and `app/ocr` may import HTTP clients or their provider libraries.
- Only modules inside `app/llm_gateway/providers` may import a provider adapter.
- Callers use the public `app/llm_gateway/__init__.py` and `app/search_gateway/__init__.py` APIs; they never name a vendor.

## Data flow

1. The upload service validates file signatures, size, and page count, then stores files under random names.
2. A background task reads the file: PDF text layer first, Tesseract for image pages.
3. If at least 10 non-whitespace characters were read, the extraction service sends only the OCR text to the configured LLM. The response is schema-validated, grounded against the OCR text, and uncertain fields are marked.
4. The user reviews, corrects, enriches, and accepts each item. Acceptance creates a `ConfirmedMedicine` and runs the resolver.
5. The resolver links exact KB matches, presents fuzzy candidates, and canonicalises ingredients. User-confirmed pack/web/typed ingredient values are authoritative for safety checks.
6. The safety service builds immutable facts and runs the pure `analyze` function. Findings and coverage are stored with the dataset label and review state.
7. The scheduler builds a proposed schedule from active medicines and the patient routine. Accepting it creates dose events.
8. The reminder service marks missed doses, extends events, and records every status change.

## Time and dates

- Instants (`created_at`, `acted_at`, review times) are naive UTC.
- Patient routine times, schedule clock times, and dose scheduled times are naive local wall-clock values in `APP_TIMEZONE`.
- Schedule math uses minutes relative to wake-up, so sleep after midnight is handled by modulo arithmetic.
- A dose after midnight belongs to the previous schedule day in `local_date`; `scheduled_time` carries the real calendar date/time.

## Data stores

- SQLite file (`DATABASE_URL`). Tables are created with `create_all` on startup; there is no migration tool in the MVP.
- Upload folder (`UPLOAD_DIR`) outside static web roots, with random file names.
- Demonstration knowledge base JSON files in `backend/app/data/kb`, loaded at startup when the KB is empty.
- Phrase files in `backend/app/data/phrases`.
- Trusted web domains in `backend/app/data/trusted_sources.json`.

## Safety and privacy boundaries

- The LLM never decides whether a safety finding exists or its severity. Severity, explanation, and source come from knowledge base rules.
- Web results supply product details only. They never create or change KB rules.
- Extraction sends only OCR text. Web extraction sends only page text and the medicine name. Translation sends only instruction text. No profile fields are sent.
- Logs contain purpose, provider, model, status, latency, and token counts, never prompts, responses, patient names, or OCR text.
- Uploaded files and database rows for a profile are deleted when the profile is deleted.