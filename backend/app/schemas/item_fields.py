"""The value of one Prescription_Item field, with where it came from.

The ``prescription_item.fields`` column stores a map of field name to ``FieldValue``.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class Provenance(StrEnum):
    """Field_Provenance: the origin label of a field value."""

    PRESCRIPTION = "Prescription"
    PACK_SCAN = "Pack_Scan"
    KNOWLEDGE_BASE = "Knowledge_Base"
    WEB_LOOKUP = "Web_Lookup"
    USER_ENTERED = "User_Entered"


class FieldValue(BaseModel):
    """One field of a Prescription_Item.

    ``value`` is None when nothing was found. ``original_value`` keeps the first extracted value
    after the User edits the field. ``uncertain`` marks an Uncertain_Field; ``confirmed`` means the
    User edited or explicitly confirmed it.
    """

    value: str | None = None
    provenance: Provenance = Provenance.PRESCRIPTION
    original_value: str | None = None
    uncertain: bool = False
    confirmed: bool = False
    source_snippet: str | None = None
    source_url: str | None = None
    retrieved_at: datetime | None = None


# All field names of a Prescription_Item (the same names the LLM extraction returns).
ITEM_FIELD_NAMES: tuple[str, ...] = (
    "medicine_name",
    "brand_name",
    "manufacturer",
    "active_ingredient",
    "strength",
    "dosage_form",
    "dose_quantity",
    "frequency",
    "meal_relation_text",
    "duration",
    "special_instructions",
    "doctor_name",
)

# Product_Detail fields: the only fields that a suggestion or a Pack_Scan may fill.
PRODUCT_DETAIL_FIELD_NAMES: tuple[str, ...] = (
    "brand_name",
    "manufacturer",
    "active_ingredient",
    "strength",
    "dosage_form",
)

# Regimen_Detail fields: they come only from the prescription or the User (Req 8.9, 9.5).
REGIMEN_FIELD_NAMES: tuple[str, ...] = (
    "dose_quantity",
    "frequency",
    "meal_relation_text",
    "duration",
    "special_instructions",
)
