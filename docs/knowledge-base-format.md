# Medicine Knowledge Base Format

The knowledge base is loaded from versioned JSON files in `backend/app/data/kb`. It is demonstration data: every record and rule must carry a source citation and a review status. Never add an unsourced medical fact. Leave a field empty instead of guessing.

## Files

| File | Contents |
| --- | --- |
| `dataset.json` | `name`, `version`, optional `label`, `is_demonstration`. |
| `ingredients.json` | Canonical ingredients, synonyms, classes, narrow-window flag. |
| `medicines.json` | Brand products and their ingredient links with strengths. |
| `interactions.json` | Interaction rules between ingredients or classes. |
| `dose_limits.json` | Daily dose limits with age bands and units. |
| `monitoring.json` | Monitoring guidance and keywords. |
| `condition_cautions.json` | Condition cautions linked to an ingredient or class. |
| `separations.json` | Minimum gaps between two ingredients. |

Every record in every file, except `dataset.json`, must have:

```json
{
  "source": "Citation text or URL",
  "review_status": "demonstration_unreviewed"
}
```

`review_status` is `demonstration_unreviewed` or `reviewed`. The loader rejects records with a missing source or review status, logs the record ID only, and continues loading the other records.

## Ingredients

```json
{
  "id": "ING-0001",
  "canonical_name": "paracetamol",
  "synonyms": ["acetaminophen"],
  "classes": ["analgesic", "antipyretic"],
  "narrow_window": false,
  "source": "NHS, Paracetamol for adults (https://www.nhs.uk/medicines/paracetamol-for-adults/)",
  "review_status": "demonstration_unreviewed"
}
```

IDs are stable strings such as `ING-0001`. Synonyms let the resolver map alternative names to one canonical ingredient.

## Medicines

```json
{
  "id": 1,
  "brand_name": "Example brand",
  "manufacturer": "Example manufacturer",
  "generic_name": "paracetamol",
  "dosage_form": "tablet",
  "therapeutic_class": "Analgesic",
  "indication_text": "Mild to moderate pain.",
  "indication_source": "Public source for the indication",
  "warnings": [],
  "ingredients": [
    {
      "ingredient_id": "ING-0001",
      "strength_value": "500",
      "strength_unit": "mg",
      "strength_basis": "per_unit"
    }
  ],
  "source": "Product label citation",
  "review_status": "demonstration_unreviewed"
}
```

`strength_basis` is `per_unit` or `per_ml`. A combination product is one medicine row with several ingredient links. `indication_text` requires `indication_source`.

## Rules

- **Interaction**: `id`, `a_kind` (`ingredient` or `class`), `a_ref`, `b_kind`, `b_ref`, `severity` (`information`, `caution`, `high`), `source_severity_label`, `explanation_en`, optional `explanation_hi`, plus source/review status. Severity always comes from this rule.
- **Dose limit**: `id`, `ingredient_id`, `age_min`, `age_max` (inclusive, nullable for an open band), `max_daily_amount`, `unit`, `note`, plus source/review status.
- **Monitoring**: `id`, `ingredient_id`, `guidance_en`, optional `guidance_hi`, `keywords`, plus source/review status.
- **Condition caution**: `id`, `a_kind`, `a_ref`, `condition_terms`, `severity`, `explanation_en`, optional `explanation_hi`, plus source/review status.
- **Separation**: `id`, `a_ref`, `b_ref`, `min_gap_minutes`, `explanation_en`, plus source/review status.

Ingredient references must exist in `ingredients.json`. Class references must match a class in the ingredient file. Unknown references are skipped and logged by ID.

## Loading and reloading

- At startup, the backend seeds the KB only when it is empty.
- Loading is idempotent: running it again does not duplicate data.
- Invalid records are skipped and logged by ID.
- After changing the files, reload with:

```bash
cd backend
python -m app.knowledge.seed --reload
```

The command refuses to replace the database if `dataset.json` is missing. `GET /api/v1/kb/meta` returns the Dataset_Label shown with safety findings, for example `MediSaathi Demonstration Dataset v1.0 – demonstration data`.

## Authoring checklist

1. Use a public regulator, national formulary, or product label as the source.
2. Put the citation in `source`; never invent a source.
3. Leave uncertain fields empty.
4. Use `demonstration_unreviewed` unless a qualified reviewer has checked the record.
5. Run the seed loader and inspect startup logs for skipped IDs.