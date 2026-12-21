"""Pure acceptance rules for extracted medicines (Requirements 5.5 and 5.6)."""

from __future__ import annotations

from typing import Mapping

from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue


def can_accept(fields: Mapping[str, FieldValue]) -> tuple[bool, list[str]]:
    """Return (allowed, field names needing attention).

    Acceptance is blocked when the medicine name is empty or when an uncertain field has
    been neither edited nor explicitly confirmed.
    """
    needs_attention: list[str] = []
    name = fields.get("medicine_name")
    if name is None or not name.value or not str(name.value).strip():
        needs_attention.append("medicine_name")

    for field_name in ITEM_FIELD_NAMES:
        field = fields.get(field_name)
        if field is not None and field.uncertain and not field.confirmed:
            needs_attention.append(field_name)

    # Preserve order while removing duplicates (medicine_name may be both empty and uncertain).
    unique = list(dict.fromkeys(needs_attention))
    return not unique, unique