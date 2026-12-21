"""Deterministic post-processing of extracted regimen text.

The LLM never decides doses. The raw text is kept, and the pure regimen parsers turn it
into structured values for a Confirmed_Medicine. A parse failure leaves the structured
value unknown and the raw text available for the User to correct.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from app.regimen import (
    Duration,
    FrequencySpec,
    MealRelation,
    Quantity,
    parse_dose_quantity,
    parse_duration,
    parse_frequency,
    parse_meal_relation,
)
from app.schemas.item_fields import FieldValue


@dataclass(frozen=True)
class ParsedRegimen:
    quantity: Quantity
    frequency: FrequencySpec
    meal_relation: MealRelation
    duration: Duration

    @property
    def parse_status(self) -> str:
        definite = self.quantity.is_known and self.frequency.is_known
        return "parsed" if definite else "partial"


def _value(fields: Mapping[str, FieldValue], name: str) -> str | None:
    field = fields.get(name)
    return field.value if field is not None else None


def parse_regimen(fields: Mapping[str, FieldValue]) -> ParsedRegimen:
    """Parse dose quantity, frequency, meal relation, and duration from item fields."""
    return ParsedRegimen(
        quantity=parse_dose_quantity(_value(fields, "dose_quantity")),
        frequency=parse_frequency(_value(fields, "frequency")),
        meal_relation=parse_meal_relation(_value(fields, "meal_relation_text")),
        duration=parse_duration(_value(fields, "duration")),
    )