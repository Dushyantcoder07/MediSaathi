# API Overview

The backend serves JSON under `/api/v1`. The authoritative schema is the OpenAPI document at `/docs` (or `/openapi.json`). All errors use one shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Plain-language message",
    "fields": [{"field": "age", "message": "Age must be a whole number from 0 to 120."}],
    "error_id": null
  }
}
```

## Health and knowledge base

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | OCR, LLM, search, and knowledge base status. Never returns keys. |
| GET | `/kb/meta` | Dataset name, version, Dataset_Label, demonstration status. |
| GET | `/kb/medicines?q=` | Autocomplete by brand or generic name. |

## Profiles

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/profiles` | Create a profile. |
| GET | `/profiles` | List profiles. |
| GET | `/profiles/{id}` | Read a profile. |
| PUT | `/profiles/{id}` | Replace profile fields and revalidate. |
| DELETE | `/profiles/{id}` | Delete the profile, its rows, and stored files. |
| POST | `/profiles/{id}/consents` | Record `{"kind": "ai"}` or `{"kind": "web"}` acknowledgement. |

Profile changes used by safety or scheduling recompute safety and mark an Accepted schedule Outdated.

## Prescriptions and items

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/profiles/{id}/prescriptions` | Multipart upload of several files. Returns one result per file. |
| POST | `/profiles/{id}/prescriptions/manual` | Create a prescription without a file. |
| GET | `/profiles/{id}/prescriptions` | List prescriptions, newest first. |
| GET | `/prescriptions/{id}` | Read status, OCR pages, and metadata. |
| GET | `/prescriptions/{id}/status` | Lightweight status for polling. |
| GET | `/prescriptions/{id}/pages/{n}.png` | Page preview for the review screen. |
| POST | `/prescriptions/{id}/retry` | Requeue a failed or manual-entry prescription. |
| DELETE | `/prescriptions/{id}` | Delete the prescription and its stored files. |
| GET | `/prescriptions/{id}/items` | List extracted/manual items. |
| POST | `/prescriptions/{id}/items` | Add an item. |
| PATCH | `/items/{id}` | Edit values or confirm uncertain fields. |
| DELETE | `/items/{id}` | Delete an item. |
| POST | `/items/{id}/accept` | Accept an item and create a ConfirmedMedicine. |

## Enrichment and pack scans

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/items/{id}/lookup` | Knowledge base suggestions. |
| POST | `/items/{id}/lookup/web` | Web suggestions; requires consent and configuration. |
| POST | `/items/{id}/suggestions/{sid}/apply` | Apply selected product-detail values. |
| POST | `/items/{id}/pack-scans` | Upload a JPG/PNG pack photo. |
| GET | `/pack-scans/{id}` | Read pack extraction and name-mismatch flag. |
| POST | `/pack-scans/{id}/apply` | Apply confirmed pack values. |

## Medicines, safety, and issues

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/profiles/{id}/medicines` | List confirmed medicines. |
| PATCH | `/medicines/{id}` | Edit monitoring note, active flag, or regimen fields. |
| DELETE | `/medicines/{id}` | Delete a medicine and cancel future pending events. |
| GET | `/medicines/{id}/candidates` | Exact or fuzzy knowledge base matches. |
| POST | `/medicines/{id}/link` | Link the user-selected KB record. |
| POST | `/profiles/{id}/safety/analyze` | Recompute and store safety findings. |
| GET | `/profiles/{id}/safety?lang=` | Stored findings with review state and display text. |
| POST | `/profiles/{id}/issues/review?lang=` | Mark a safety or schedule issue reviewed. |
| DELETE | `/profiles/{id}/issues/review/{key}` | Reopen an issue. |

There is deliberately no endpoint that changes a medicine because of a finding.

## Schedule, doses, instructions, dashboard, demo

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/profiles/{id}/schedule/propose` | Build a Proposed schedule. |
| GET | `/profiles/{id}/schedule?view=&lang=` | Current proposal or the schedule in effect. |
| POST | `/schedule/{id}/accept` | Accept a proposal and create dose events. |
| POST | `/profiles/{id}/doses/sync` | Mark overdue doses Missed and extend events. |
| GET | `/profiles/{id}/doses/due` | Pending doses inside the Grace_Window. |
| GET | `/profiles/{id}/doses` | History with `from`, `to`, `medicine_id`, `status` filters. |
| POST | `/doses/{id}/status` | Set `taken`, `skipped`, or undo to `pending`. |
| GET | `/profiles/{id}/instructions?lang=` | Instruction cards for active medicines. |
| GET | `/phrases?lang=` | Curated phrases and fallback flags. |
| GET | `/profiles/{id}/dashboard` | Counts, today's doses, upcoming doses, and 7-day chart data. |
| POST | `/demo/load?accept=` | Create the fictional demo patient. |