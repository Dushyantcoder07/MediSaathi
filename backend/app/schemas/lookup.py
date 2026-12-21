"""Product detail enrichment schemas: suggestions, pack scans, and the apply requests.

``ProductDetails`` has no dose, frequency, meal relation, or duration field and forbids extra
keys, so a suggestion cannot carry a Regimen_Detail (Req 8.9, 9.5).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.item_fields import PRODUCT_DETAIL_FIELD_NAMES, FieldValue


class ProductIngredient(BaseModel):
    name: str
    strength: str | None = None  # text such as "500 mg", as found in the source


class ProductDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_name: str | None = None
    manufacturer: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    ingredients: list[ProductIngredient] = Field(default_factory=list)


class EnrichmentSuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    source_type: Literal["kb", "web"]
    payload: ProductDetails = Field(default_factory=ProductDetails)
    source_url: str | None = None
    source_snippet: str | None = None
    source_tier: Literal["official", "pharmacy_listing"] | None = None
    retrieved_at: datetime | None = None
    match_score: float | None = None
    state: str = "suggested"
    sources: list[str] = Field(default_factory=list)


class LookupResponse(BaseModel):
    """Suggestions for one item. An empty list means no match was found."""

    suggestions: list[EnrichmentSuggestionRead] = Field(default_factory=list)


def _check_product_fields(names):
    if any(n not in PRODUCT_DETAIL_FIELD_NAMES for n in names):
        raise ValueError("only product detail fields can be applied")
    return names


class SuggestionApplyRequest(BaseModel):
    """Apply one suggestion. ``fields`` limits which product detail fields are written;
    None means all fields that the suggestion has."""

    fields: list[str] | None = None

    @field_validator("fields")
    @classmethod
    def _product_fields_only(cls, value):
        return value if value is None else _check_product_fields(value)


class PackScanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    status: str
    # Product detail field name -> value with its snippet and uncertainty. No regimen fields.
    extracted: dict[str, FieldValue] | None = None
    # True when the medicine name on the pack does not approximately match the item name.
    name_mismatch: bool = False
    created_at: datetime | None = None


class PackScanApplyRequest(BaseModel):
    """The User confirms each value to apply. A different-looking pack needs ``confirm_mismatch``."""

    fields: list[str] = Field(min_length=1)
    confirm_mismatch: bool = False

    @field_validator("fields")
    @classmethod
    def _product_fields_only(cls, value):
        return _check_product_fields(value)
