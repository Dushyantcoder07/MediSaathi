"""Immutable knowledge records used by the pure resolver core.

The service builds these from the ORM rows. Keeping them separate from the database makes
name matching and ingredient canonicalisation deterministic and testable.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

MatchType = Literal["exact", "candidates", "unidentified"]


@dataclass(frozen=True)
class KbIngredientRecord:
    id: str
    canonical_name: str
    synonyms: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    narrow_window: bool = False


@dataclass(frozen=True)
class KbMedicineIngredientRecord:
    ingredient_id: str
    name: str
    strength_value: Decimal | None = None
    strength_unit: str | None = None
    strength_basis: str | None = None


@dataclass(frozen=True)
class KbMedicineRecord:
    id: int
    brand_name: str
    manufacturer: str | None = None
    generic_name: str | None = None
    dosage_form: str | None = None
    ingredients: tuple[KbMedicineIngredientRecord, ...] = ()


@dataclass(frozen=True)
class KnowledgeIndex:
    medicines: tuple[KbMedicineRecord, ...] = ()
    ingredients: tuple[KbIngredientRecord, ...] = ()


@dataclass(frozen=True)
class NormalizedName:
    """A name after normalisation.

    ``text`` keeps a trailing strength (``dolo 650``); ``base`` drops it (``dolo``) and
    ``strength_hint`` keeps it (``650``). Matching uses the hint to avoid treating two
    strengths of one brand as the same exact product.
    """

    text: str
    base: str
    strength_hint: str | None = None


@dataclass(frozen=True)
class MedicineCandidate:
    kb_medicine_id: int
    brand_name: str
    manufacturer: str | None
    generic_name: str | None
    dosage_form: str | None
    score: float


@dataclass(frozen=True)
class MatchResult:
    match_type: MatchType
    candidates: tuple[MedicineCandidate, ...] = ()

    @property
    def best(self) -> MedicineCandidate | None:
        return self.candidates[0] if self.candidates else None


@dataclass(frozen=True)
class CanonicalIngredient:
    """Result of mapping a written ingredient name to the canonical knowledge base."""

    name: str
    ingredient_id: str | None
    mapped: bool