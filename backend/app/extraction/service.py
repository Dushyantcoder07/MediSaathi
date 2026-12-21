"""LLM structured extraction with schema validation and grounding.

Only OCR text or retrieved page text is sent to the gateway. No patient profile fields are
ever included (Requirements 4.10, 27.4, and 27.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.extraction import prompts
from app.extraction.grounding import ground_field, ground_ingredient
from app.extraction.schemas import PACK_SCHEMA, PRESCRIPTION_SCHEMA, WEB_PRODUCT_SCHEMA
from app.llm_gateway import (
    LLMGateway,
    LLMInvalidJson,
    LLMRequest,
)
from app.schemas.item_fields import (
    ITEM_FIELD_NAMES,
    PRODUCT_DETAIL_FIELD_NAMES,
    FieldValue,
    Provenance,
)
from app.schemas.llm_outputs import (
    PackScanOutput,
    PrescriptionExtractionOutput,
    ProductDetailsOutput,
    WebProductDetailsOutput,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


class ExtractionFailed(Exception):
    """The LLM answer did not match the schema twice, so extraction failed."""


@dataclass(frozen=True)
class GroundedIngredient:
    name: FieldValue
    strength: FieldValue

    def text(self) -> str:
        parts = [self.name.value or ""]
        if self.strength.value:
            parts.append(self.strength.value)
        return " ".join(part for part in parts if part)


@dataclass(frozen=True)
class GroundedProduct:
    """Product details grounded in one source text.

    ``fields`` holds the five Product_Detail fields. ``ingredients`` keeps the per-ingredient
    values so a web suggestion can build a ProductDetails list.
    """

    fields: dict[str, FieldValue]
    ingredients: tuple[GroundedIngredient, ...] = ()

    @property
    def active_ingredient(self) -> FieldValue:
        return self.fields["active_ingredient"]


def complete_validated(
    gateway: LLMGateway,
    request: LLMRequest,
    model: type[ModelT],
    *,
    attempts: int = 2,
) -> ModelT:
    """Call the gateway and validate its JSON against ``model``.

    A schema error or invalid JSON is retried once (Requirement 4.4). Other gateway errors
    are not retried here and propagate to the caller.
    """
    for attempt in range(attempts):
        try:
            result = gateway.complete_json(request)
            return model.model_validate(result.data)
        except (ValidationError, LLMInvalidJson):
            if attempt + 1 >= attempts:
                raise ExtractionFailed(
                    "The AI answer could not be read. Please try again or enter the medicines by hand."
                ) from None
    raise ExtractionFailed("The AI answer could not be read.")  # pragma: no cover


def _timeout(settings: Settings, override: float | None) -> float:
    return float(override if override is not None else settings.llm_timeout_seconds)


def extract_prescription(
    ocr_text: str,
    gateway: LLMGateway,
    settings: Settings,
    *,
    timeout_s: float | None = None,
) -> list[dict[str, FieldValue]]:
    """Return one grounded field map per medicine line in the OCR text."""
    request = LLMRequest(
        purpose="extraction",
        system=prompts.PRESCRIPTION_SYSTEM,
        user=prompts.prescription_prompt(ocr_text),
        json_schema=PRESCRIPTION_SCHEMA,
        timeout_s=_timeout(settings, timeout_s),
    )
    output = complete_validated(gateway, request, PrescriptionExtractionOutput)
    return [
        {name: ground_field(getattr(item, name), ocr_text) for name in ITEM_FIELD_NAMES}
        for item in output.items
    ]


def _ground_product(
    output: ProductDetailsOutput,
    source_text: str,
    provenance: Provenance,
) -> GroundedProduct:
    fields: dict[str, FieldValue] = {
        name: ground_field(getattr(output, name), source_text, provenance)
        for name in PRODUCT_DETAIL_FIELD_NAMES
        if name != "active_ingredient"
    }
    ingredients: list[GroundedIngredient] = []
    for ingredient in output.ingredients:
        grounded = ground_ingredient(
            ingredient.name,
            ingredient.strength,
            ingredient.source_text,
            ingredient.confidence,
            source_text,
            provenance,
        )
        if grounded is not None:
            ingredients.append(GroundedIngredient(name=grounded[0], strength=grounded[1]))

    if ingredients:
        parts = [ingredient.text() for ingredient in ingredients if ingredient.text()]
        snippets = [
            ingredient.name.source_snippet
            for ingredient in ingredients
            if ingredient.name.source_snippet
        ]
        uncertain = any(
            ingredient.name.uncertain or ingredient.strength.uncertain
            for ingredient in ingredients
        )
        active = FieldValue(
            value="; ".join(parts) if parts else None,
            provenance=provenance,
            original_value="; ".join(parts) if parts else None,
            uncertain=uncertain,
            confirmed=False,
            source_snippet=snippets[0] if snippets else None,
        )
    else:
        active = FieldValue(provenance=provenance, uncertain=True)
    fields["active_ingredient"] = active
    return GroundedProduct(fields=fields, ingredients=tuple(ingredients))


def extract_pack(
    ocr_text: str,
    gateway: LLMGateway,
    settings: Settings,
    *,
    timeout_s: float | None = None,
) -> GroundedProduct:
    """Extract Product_Details from pack OCR text. The schema has no regimen fields."""
    request = LLMRequest(
        purpose="pack_extraction",
        system=prompts.PACK_SYSTEM,
        user=prompts.pack_prompt(ocr_text),
        json_schema=PACK_SCHEMA,
        timeout_s=_timeout(settings, timeout_s),
    )
    output = complete_validated(gateway, request, PackScanOutput)
    return _ground_product(output, ocr_text, Provenance.PACK_SCAN)


def extract_web_product(
    page_text: str,
    medicine_name: str,
    gateway: LLMGateway,
    settings: Settings,
    *,
    timeout_s: float | None = None,
) -> GroundedProduct:
    """Extract Product_Details from one trusted page. Only page text and name are sent."""
    request = LLMRequest(
        purpose="web_details",
        system=prompts.WEB_SYSTEM,
        user=prompts.web_prompt(page_text, medicine_name),
        json_schema=WEB_PRODUCT_SCHEMA,
        timeout_s=_timeout(settings, timeout_s),
    )
    output = complete_validated(gateway, request, WebProductDetailsOutput)
    return _ground_product(output, page_text, Provenance.WEB_LOOKUP)