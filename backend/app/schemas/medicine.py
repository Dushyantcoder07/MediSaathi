"""Confirmed medicine, ingredient, and knowledge base candidate schemas.

Decimal values (strengths, units per dose) are written to JSON as text so that no digit is lost.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.regimen.types import FrequencyKind, MealRelation
from app.schemas.common import TimeStr


class MedicineIngredientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name_raw: str
    canonical_ingredient_id: int | None = None  # None means an unmapped ingredient
    strength_value: Decimal | None = None
    strength_unit: str | None = None
    strength_basis: str | None = None  # per_unit | per_ml
    provenance: str | None = None
    source_url: str | None = None


class MedicineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    prescription_id: int | None = None
    item_id: int | None = None
    display_name: str
    brand_name: str | None = None
    manufacturer: str | None = None
    dosage_form: str | None = None
    kb_medicine_id: int | None = None
    match_type: str | None = None  # exact | candidates | unidentified
    rx_strength_text: str | None = None
    rx_ingredient_text: str | None = None
    dose_text: str | None = None
    units_per_dose: Decimal | None = None
    dose_unit: str | None = None
    frequency_kind: str | None = None
    frequency_text: str | None = None
    pattern: list[float] | None = None
    fixed_times: list[str] | None = None
    interval_hours: int | None = None
    doses_per_day: int | None = None
    meal_relation: str | None = None
    duration_days: int | None = None
    duration_ongoing: bool = False
    special_instructions: str | None = None
    monitoring_note: str | None = None
    doctor_name: str | None = None
    active: bool = True
    start_date: date | None = None
    parse_status: str | None = None
    created_at: datetime
    ingredients: list[MedicineIngredientRead] = Field(default_factory=list)


class MedicineUpdate(BaseModel):
    """PATCH body. Only the fields that are sent are changed (see ``model_fields_set``)."""

    display_name: str | None = None
    monitoring_note: str | None = None
    active: bool | None = None
    dose_text: str | None = None
    units_per_dose: Decimal | None = None
    dose_unit: str | None = None
    frequency_kind: FrequencyKind | None = None
    frequency_text: str | None = None
    pattern: list[float] | None = None
    fixed_times: list[TimeStr] | None = None
    interval_hours: int | None = Field(default=None, gt=0)
    doses_per_day: int | None = Field(default=None, gt=0)
    meal_relation: MealRelation | None = None
    duration_days: int | None = Field(default=None, gt=0)
    duration_ongoing: bool | None = None
    special_instructions: str | None = None
    doctor_name: str | None = None


class MedicineCandidate(BaseModel):
    """A knowledge base record that approximately matches a medicine. Never linked automatically."""

    kb_medicine_id: int
    brand_name: str
    manufacturer: str | None = None
    generic_name: str | None = None
    dosage_form: str | None = None
    score: float


class CandidatesResponse(BaseModel):
    match_type: Literal["exact", "candidates", "unidentified"]
    candidates: list[MedicineCandidate] = Field(default_factory=list)


class MedicineLinkRequest(BaseModel):
    kb_medicine_id: int
