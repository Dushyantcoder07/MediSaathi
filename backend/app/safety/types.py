"""Immutable input and output types of the Safety_Engine core.

Every class is a frozen data class whose fields are hashable (tuples instead of lists,
tuples of pairs instead of dicts), so the pure ``analyze`` function cannot change its
inputs and results can be compared and hashed. No database, network, or LLM access here.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.frozen import Pairs


class Severity(StrEnum):
    INFORMATION = "information"
    CAUTION = "caution"
    HIGH = "high"


class Indicator(StrEnum):
    """The four user-facing indicators (each has its own icon, colour, and text)."""

    INFORMATION = "information"
    CAUTION = "caution"
    HIGH_PRIORITY = "high_priority"
    VERIFICATION_REQUIRED = "verification_required"


class FindingType(StrEnum):
    DUPLICATE_INGREDIENT = "duplicate_ingredient"
    INTERACTION = "interaction"
    DOSE_LIMIT = "dose_limit"
    MISSING_INFORMATION = "missing_information"
    AMBIGUOUS_INFORMATION = "ambiguous_information"
    PRESCRIPTION_CONFLICT = "prescription_conflict"
    MONITORING = "monitoring"
    ALLERGY = "allergy"
    CONDITION_CAUTION = "condition_caution"
    UNIDENTIFIED_MEDICINE = "unidentified_medicine"
    PRODUCT_MISMATCH = "product_mismatch"
    UNMAPPED_INGREDIENT = "unmapped_ingredient"
    CHECK_NOT_PERFORMED = "check_not_performed"


def indicator_of(severity: Severity, verification_required: bool) -> Indicator:
    """Derive the indicator: high is high_priority, else verification_required, else severity."""
    if severity == Severity.HIGH:
        return Indicator.HIGH_PRIORITY
    if verification_required:
        return Indicator.VERIFICATION_REQUIRED
    return Indicator(severity.value)


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PatientFacts:
    """Patient data the checks need. Allergies and conditions are already normalised."""

    age: int
    weight_kg: Decimal | None = None
    allergies_norm: tuple[str, ...] = ()
    conditions_norm: tuple[str, ...] = ()


@dataclass(frozen=True)
class IngredientFact:
    """One active ingredient of a confirmed medicine, from any confirmed source.

    ``canonical_id`` is None for an unmapped ingredient; ``name_norm`` is then used for
    matching. ``strength_unit`` is ``mcg``, ``mg``, ``g``, ``IU``, or another text.
    ``basis`` is ``per_unit`` or ``per_ml``. ``provenance`` is the Field_Provenance label.
    """

    canonical_id: str | None
    name_norm: str
    strength_value: Decimal | None = None
    strength_unit: str | None = None
    basis: str | None = None
    provenance: str = ""


@dataclass(frozen=True)
class MedicineFacts:
    """One active confirmed medicine as the Safety_Engine sees it.

    ``daily_units`` is units per day from the regimen parser (None when not definite).
    ``frequency_kind`` is the regimen frequency kind, for example ``pattern`` or ``unknown``.
    ``units_per_dose`` and ``frequency_text`` are additions to the design sketch that the
    missing-information and prescription-conflict checks need; both default to None.
    """

    id: int
    display_name: str
    brand_norm: str
    prescription_id: int | None
    doctor: str | None
    kb_medicine_id: int | None
    ingredients: tuple[IngredientFact, ...]
    daily_units: Decimal | None
    dose_unit: str | None
    frequency_kind: str
    duration_known: bool
    strength_text: str | None
    rx_strength_text: str | None
    rx_ingredient_text: str | None
    monitoring_note: str | None
    special_instructions: str | None
    unidentified: bool
    units_per_dose: Decimal | None = None
    frequency_text: str | None = None


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Explanation:
    """Rule explanation text in English and, when curated, Hindi."""

    en: str = ""
    hi: str | None = None


@dataclass(frozen=True)
class Finding:
    """One Safety_Finding. ``params`` and ``details`` are sorted (key, value) pairs."""

    id: str
    inputs_hash: str
    type: FindingType
    severity: Severity
    verification_required: bool
    indicator: Indicator
    medicine_ids: tuple[int, ...]
    ingredient: str | None
    message_key: str
    params: Pairs
    explanation: Explanation
    source: str
    dataset_label: str
    details: Pairs = ()


@dataclass(frozen=True)
class Coverage:
    """What the checks could not cover, so the UI can say what was not checked."""

    ingredients_without_dose_limit: tuple[str, ...] = ()
    ingredients_without_interaction_rules: tuple[str, ...] = ()


@dataclass(frozen=True)
class AnalysisResult:
    findings: tuple[Finding, ...]
    coverage: Coverage = Coverage()
    unchecked_allergies: tuple[str, ...] = ()
