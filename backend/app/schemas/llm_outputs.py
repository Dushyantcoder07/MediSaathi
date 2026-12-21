"""Schemas for the JSON that the LLM returns.

Every model forbids extra keys (a wrong or invented key fails validation) and accepts null for
every value. The Extraction_Service still checks each value against the source text (grounding)
after validation; passing the schema does not make a value trustworthy.

* ``PrescriptionExtractionOutput``: medicine lines read from prescription OCR text.
* ``PackScanOutput``: Product_Details read from a medicine pack. It has NO regimen fields.
* ``WebProductDetailsOutput``: Product_Details read from a retrieved web page. It has NO regimen
  fields either.
"""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _number_to_text(value):
    """LLMs often return 650 instead of "650". Turn plain numbers into text (not booleans)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


def _none_to_empty_list(value):
    return [] if value is None else value


# A text value that may be null, and that accepts a number as text.
LlmText = Annotated[str | None, BeforeValidator(_number_to_text)]
Confidence = Annotated[float | None, Field(ge=0, le=1)]


class _LlmModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LlmField(_LlmModel):
    """One extracted value with the text it was taken from and the model's confidence (0 to 1)."""

    value: LlmText = None
    source_text: LlmText = None
    confidence: Confidence = None


class PrescriptionItemOutput(_LlmModel):
    """One medicine line of a prescription."""

    medicine_name: LlmField | None = None
    brand_name: LlmField | None = None
    manufacturer: LlmField | None = None
    active_ingredient: LlmField | None = None
    strength: LlmField | None = None
    dosage_form: LlmField | None = None
    dose_quantity: LlmField | None = None
    frequency: LlmField | None = None
    meal_relation_text: LlmField | None = None
    duration: LlmField | None = None
    special_instructions: LlmField | None = None
    doctor_name: LlmField | None = None


class PrescriptionExtractionOutput(_LlmModel):
    items: Annotated[list[PrescriptionItemOutput], BeforeValidator(_none_to_empty_list)] = Field(
        default_factory=list
    )


class IngredientOutput(_LlmModel):
    """One active ingredient with its strength, as written on a pack or page."""

    name: LlmText = None
    strength: LlmText = None
    source_text: LlmText = None
    confidence: Confidence = None


class ProductDetailsOutput(_LlmModel):
    """Product_Details only: no dose, frequency, meal relation, or duration."""

    brand_name: LlmField | None = None
    manufacturer: LlmField | None = None
    strength: LlmField | None = None
    dosage_form: LlmField | None = None
    ingredients: Annotated[list[IngredientOutput], BeforeValidator(_none_to_empty_list)] = Field(
        default_factory=list
    )


class PackScanOutput(ProductDetailsOutput):
    """Product_Details read from the OCR text of a Pack_Scan."""


class WebProductDetailsOutput(ProductDetailsOutput):
    """Product_Details read from the text of a trusted web page."""
