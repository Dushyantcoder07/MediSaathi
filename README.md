# MediSaathi – Smart Medication Clarity Assistant

MediSaathi helps a patient or caregiver turn several prescriptions from different doctors into one understandable daily routine in English, Hindi, or Marwari. It supports SDG 3 (Good Health and Well-Being).

**MediSaathi is a decision-support and clarity tool. It does not prescribe, change, stop, substitute, or combine medicines. Every warning must be checked with a doctor or pharmacist.**

## What it does

- Reads prescription images and PDFs with OCR (Tesseract + PyMuPDF).
- Uses a configured LLM only to structure the OCR text. Every value is checked against the source text and marked uncertain when it cannot be found.
- Lets the user correct and confirm every value before it is used.
- Maps brand names to active ingredients using a labelled, versioned demonstration knowledge base.
- Runs deterministic safety checks: duplicate ingredients, interactions, dose limits, missing/ambiguous information, monitoring, allergies, condition cautions, and product mismatches.
- Proposes a daily schedule, tracks doses, and shows a 7-day history.
- Shows medicine instructions in English, Hindi, or Marwari, with Hindi fallback for missing Marwari phrases.

## Architecture at a glance

```text
React + Vite + Tailwind (frontend)
            |  REST /api/v1
FastAPI (backend) ---- SQLite (one file)
   |          |           |
 OCR       LLM Gateway   Knowledge base
   |       Search Gateway (optional web lookup)
   +------ private upload folder
```

The backend has three layers: API routes, services, and pure cores. Safety, scheduling, regimen parsing, and phrase rendering are deterministic Python with no network, LLM, or database access. See [docs/architecture.md](docs/architecture.md).

## Prerequisites

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- Tesseract OCR with English (`eng`) and Hindi (`hin`) language data, for reading images and scanned PDFs.
- Optional: an LLM provider API key, for AI extraction and translation.
- Optional: a Tavily API key, for online product-detail lookup.
- Optional: Docker Desktop with Docker Compose v2, if you prefer containers.

### Install Tesseract on Windows

1. Download the Tesseract installer from the UB Mannheim build: <https://github.com/UB-Mannheim/tesseract/wiki>.
2. Run the installer. On the component screen, select **Additional language data** and include **Hindi** (`hin`). English is included by default.
3. Add the install folder, usually `C:\Program Files\Tesseract-OCR`, to `PATH`. Alternatively set `TESSERACT_CMD` in `backend/.env` to the full path of `tesseract.exe`.
4. Open a new terminal and verify:

   ```powershell
   tesseract --version
   tesseract --list-langs
   ```

   The language list must include `eng` and `hin`.

On macOS: `brew install tesseract tesseract-lang` (or install the Hindi data separately). On Debian/Ubuntu: `sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin`.

## Quick start without Docker

### 1. Create environment files

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Edit `backend/.env` if you want AI extraction or web lookup. The defaults work without any key, with manual entry.

### 2. Install dependencies

Using the Makefile:

```bash
make install
```

Or manually:

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cd ../frontend
npm ci
```

### 3. Run

```bash
make dev
```

This starts the backend on <http://localhost:8000> and the frontend on <http://localhost:5173>.

Manual alternative, in two terminals:

```bash
# Terminal 1, from backend/, with the virtualenv active
uvicorn app.main:app --reload --port 8000

# Terminal 2, from frontend/
npm run dev
```

Open <http://localhost:5173>. The API documentation is at <http://localhost:8000/docs>.

### 4. Load the demo patient

On the home page, choose **Load demo patient**. To also accept the clear items and propose a schedule, call:

```bash
curl -X POST "http://localhost:8000/api/v1/demo/load?accept=true"
```

Then open the Dashboard, Safety checks, and Daily schedule pages. The demo includes a duplicate ingredient, an interaction, a monitoring medicine, a timing conflict, an ambiguous item, and an item with only name/manufacturer/timing.

## Run with Docker

Docker uses three services: a SQLite volume initializer (`db`), the FastAPI backend, and an nginx-served frontend that proxies `/api` to the backend.

```bash
make docker-up
```

Open <http://localhost:8080>. The API is at <http://localhost:8000/api/v1> and the docs at <http://localhost:8000/docs>.

Useful commands:

```bash
make docker-logs     # follow logs
make docker-down     # stop containers (the data volume is kept)
make docker-build    # rebuild images
```

The images are defined in `backend/Dockerfile`, `frontend/Dockerfile`, and `docker/db/Dockerfile`. `make docker-up` passes `backend/.env` to Compose, so put your API keys there. The frontend container proxies `/api` to the backend, so the browser uses one origin.

The SQLite database and uploaded files live in the named volume `medisaathi_data`. Back them up by copying `medisaathi.db` and `uploads` from the volume. There is no PostgreSQL/MySQL server: SQLite is embedded in the backend process, and the small `db` container only prepares and keeps the shared volume mounted.

## Configuration

All backend settings are environment variables. `backend/.env.example` lists every name without secrets. The real `.env` files are git-ignored.

> **Docker note:** use `make docker-up`. Plain `docker compose up` does not read `backend/.env`, so web lookup and LLM settings would be empty inside the container.

| Variable | Meaning | Default |
| --- | --- | --- |
| `APP_TIMEZONE` | Time zone for schedules and missed doses | `Asia/Kolkata` |
| `DATABASE_URL` | SQLAlchemy URL | `sqlite:///./storage/medisaathi.db` |
| `UPLOAD_DIR` | Private upload folder | `./storage/uploads` |
| `MAX_UPLOAD_MB`, `MAX_FILES_PER_UPLOAD`, `MAX_PDF_PAGES` | Upload limits | `10`, `10`, `10` |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173` |
| `TESSERACT_CMD` | Full path to Tesseract, if not on PATH | empty |
| `OCR_LANGS` | Tesseract language data | `eng+hin` |
| `OCR_TIMEOUT_SECONDS` | OCR time limit | `60` |
| `LLM_PROVIDER` | `openai`, `groq`, `gemini`, `openai_compatible`, or empty | empty (AI off) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI settings | empty |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq settings | empty |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini settings | empty |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Custom OpenAI-compatible server; key/model override provider-specific values | empty |
| `LLM_JSON_MODE` | `auto`, `json_schema`, `json_object`, `prompt` | `auto` |
| `LLM_TIMEOUT_SECONDS` | LLM call time limit | `60` |
| `WEB_LOOKUP_ENABLED` | Enable online product lookup | `false` |
| `SEARCH_PROVIDER`, `SEARCH_API_KEY`, `SEARCH_TIMEOUT_SECONDS` | Search provider settings | `tavily`, empty, `30` |
| `TRUSTED_SOURCES_FILE`, `LOOKUP_CACHE_TTL_DAYS` | Domain allow-list and cache | `app/data/trusted_sources.json`, `7` |
| `GRACE_WINDOW_MINUTES` | Time after a dose before it becomes Missed | `60` |
| `VITE_API_BASE_URL` (frontend) | Backend base URL | `http://localhost:8000/api/v1` |

Provider setup is in [docs/llm-providers.md](docs/llm-providers.md). Web lookup setup and the exact data sent are in [docs/web-lookup.md](docs/web-lookup.md).

## Tests

```bash
make test             # backend and frontend
make test-backend     # pytest only
make test-frontend    # Vitest only
```

The integration tests use fake LLM and search providers and PDFs with a text layer, so they do not need Tesseract, a network, or API keys.

## Documentation

- [Architecture and module boundaries](docs/architecture.md)
- [API overview](docs/api-overview.md)
- [Knowledge base format](docs/knowledge-base-format.md)
- [Phrase templates and adding a language](docs/phrase-templates.md)
- [Scheduler rules](docs/scheduler-rules.md)
- [Web lookup setup and privacy](docs/web-lookup.md)
- [LLM provider setup and adding an adapter](docs/llm-providers.md)
- [Demo walkthrough](docs/demo-walkthrough.md)
- [Medical disclaimer in English and Hindi](docs/medical-disclaimer.md)

## Known limitations of the MVP

- Tesseract reads printed text much better than handwriting. Handwritten prescriptions often need manual correction or entry.
- OCR needs Tesseract and the `hin` language data for Hindi. PDFs with an embedded text layer do not need Tesseract.
- AI extraction, translation, and web lookup need the corresponding configuration. Without a key, the app keeps OCR text and offers manual entry.
- Safety knowledge comes only from the bundled demonstration dataset. It is not a complete drug database and is labelled as demonstration data.
- Reminders work only while MediSaathi is open in a browser. There are no SMS, push, or background notifications.
- There is no login, multi-user account, or cloud sync. Data stays on one machine.
- The MVP uses SQLite and `create_all` on startup. There is no migration tool; back up the database before upgrading.
- This is a one-day-build MVP, not a certified medical device.

## Medical disclaimer

**English:** MediSaathi helps you understand your medicines. It does not replace advice, diagnosis, or prescriptions from a doctor or pharmacist.

**हिंदी:** मेडीसाथी आपकी दवाओं को समझने में मदद करता है। यह डॉक्टर या फार्मासिस्ट की सलाह, निदान या पर्चे की जगह नहीं लेता।

Always verify a medicine, dose, or warning with a doctor or pharmacist before changing anything.