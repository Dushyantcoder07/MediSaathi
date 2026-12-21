"""Grounding: every LLM value must be found in the source text.

The LLM only structures text; it must not fill values from its own knowledge. A value that
cannot be located in the source is emptied and marked uncertain (Requirements 4.5 to 4.9,
8.7, 8.8, and 9.4).
"""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from app.schemas.item_fields import FieldValue, Provenance
from app.schemas.llm_outputs import LlmField

GROUNDING_THRESHOLD = 80
LOW_CONFIDENCE_THRESHOLD = 0.6

_WHITESPACE = re.compile(r"\s+")


def normalize_text(value: str | None) -> str:
    """Lower-case, NFKC, punctuation to spaces, collapsed whitespace."""
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text)
    return _WHITESPACE.sub(" ", text).strip()


def is_grounded(value: str | None, source_text: str | None, threshold: int = GROUNDING_THRESHOLD) -> bool:
    """True when ``value`` appears approximately in ``source_text``."""
    needle = normalize_text(value)
    haystack = normalize_text(source_text)
    if not needle or not haystack:
        return False
    return fuzz.partial_ratio(needle, haystack) >= threshold


def ground_field(
    field: LlmField | None,
    source_text: str,
    provenance: Provenance = Provenance.PRESCRIPTION,
) -> FieldValue:
    """Turn one LLM field into a stored FieldValue with uncertainty and a snippet.

    A value is kept only when it is found in ``source_text``. Low model confidence or a
    missing/ungrounded snippet marks the field uncertain even when the value itself is
    present, so the User is asked to check it.
    """
    if field is None:
        return FieldValue(provenance=provenance, uncertain=True)

    value = field.value.strip() if isinstance(field.value, str) else field.value
    snippet = field.source_text.strip() if isinstance(field.source_text, str) else field.source_text
    snippet_found = bool(snippet) and is_grounded(snippet, source_text)
    value_found = bool(value) and is_grounded(value, source_text)
    low_confidence = field.confidence is not None and field.confidence < LOW_CONFIDENCE_THRESHOLD

    uncertain = not value_found or not snippet_found or low_confidence
    return FieldValue(
        value=value if value_found else None,
        provenance=provenance,
        original_value=value if value_found else None,
        uncertain=uncertain,
        confirmed=False,
        source_snippet=snippet if snippet_found else None,
    )


def ground_ingredient(
    name: str | None,
    strength: str | None,
    source_text: str | None,
    confidence: float | None,
    ocr_text: str,
    provenance: Provenance = Provenance.PRESCRIPTION,
) -> tuple[FieldValue, FieldValue] | None:
    """Ground one ingredient name and strength. Returns None when the name is not found."""
    name_field = ground_field(
        LlmField(value=name, source_text=source_text, confidence=confidence),
        ocr_text,
        provenance,
    )
    if name_field.value is None:
        return None
    strength_field = ground_field(
        LlmField(value=strength, source_text=source_text, confidence=confidence),
        ocr_text,
        provenance,
    )
    return name_field, strength_field