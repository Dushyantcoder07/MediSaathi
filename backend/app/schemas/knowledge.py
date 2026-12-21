"""Knowledge base schemas for the meta and medicine search endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class KbMeta(BaseModel):
    """Identifies the dataset behind every finding (the Dataset_Label)."""

    name: str
    version: str
    dataset_label: str
    is_demonstration: bool = True
    loaded_at: datetime | None = None


class KbIngredientStrength(BaseModel):
    name: str
    strength_value: Decimal | None = None
    strength_unit: str | None = None
    strength_basis: str | None = None  # per_unit | per_ml


class KbMedicineRead(BaseModel):
    id: int
    brand_name: str
    manufacturer: str | None = None
    generic_name: str | None = None
    dosage_form: str | None = None
    therapeutic_class: str | None = None
    indication_text: str | None = None
    indication_source: str | None = None
    ingredients: list[KbIngredientStrength] = Field(default_factory=list)
