# Phrase Templates and Languages

Curated phrases live in `backend/app/data/phrases/`:

- `en.json`: English source phrases.
- `hi.json`: Hindi phrases. It must have the same keys as English.
- `mwr.json`: optional Marwari drafts. Every entry is an object with `reviewed: false` until a native speaker checks it.

A phrase is a string with optional `{placeholders}`:

```json
{
  "frequency.times_per_day": "{count} times a day",
  "meal.Before_Food": "Before food"
}
```

Marwari entries include a review flag:

```json
{
  "meal.Before_Food": {"text": "जीमण सूं पैलां", "reviewed": false}
}
```

## Rendering and fallback

`render_phrase(key, language, params)` returns text, the language actually used, and a fallback flag:

1. Requested language.
2. For Marwari: Hindi.
3. English.
4. Empty text if no dictionary contains the key. A raw internal key is never shown.

Doses, strengths, and numbers are inserted exactly as stored. They never go through the LLM.

## Required Hindi meal phrases

| Meal relation | Hindi |
| --- | --- |
| Before food | `खाना खाने से पहले` |
| After food | `खाना खाने के बाद` |
| With food | `खाने के साथ` |
| At bedtime | `सोने से पहले` |

## Adding or changing a phrase

1. Add the key to `en.json` with English text.
2. Add the same key to `hi.json` with the Hindi text. Keep placeholders identical.
3. Optionally add a Marwari entry as `{"text": "...", "reviewed": false}`.
4. Do not describe a regimen as safe, approved, or risk-free.
5. Do not advise a double dose after a missed dose. The missed-dose guidance must tell the user not to double and to ask a doctor or pharmacist.
6. Use the phrase from the backend (`t()` / instruction cards) or the frontend (`t()` in `frontend/src/i18n`). The frontend has its own interface dictionaries in `frontend/src/i18n/en.json` and `hi.json`.

## Adding a Supported_Language

The MVP supports English, Hindi, and Marwari. Adding another language requires:

1. A new phrase file, for example `gu.json`, with translated keys.
2. Adding the language to the backend language allow-list and fallback map.
3. Adding the language to the frontend `INSTRUCTION_LANGUAGES` and dictionaries.
4. Native-speaker review of medical wording before setting `reviewed: true`.
5. Tests for key parity, fallback behaviour, and number preservation.