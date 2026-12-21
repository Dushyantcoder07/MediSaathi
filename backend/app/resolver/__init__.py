"""Medicine resolver: name matching, knowledge base linking, ingredient canonicalisation."""

from app.resolver.core import (
    canonicalize_ingredient,
    canonicalize_many,
    match_medicine,
    normalize_name,
    normalize_name_with_hint,
    parse_name,
)
from app.resolver.types import (
    CanonicalIngredient,
    KbIngredientRecord,
    KbMedicineIngredientRecord,
    KbMedicineRecord,
    KnowledgeIndex,
    MatchResult,
    MedicineCandidate,
    NormalizedName,
)

__all__ = [
    "CanonicalIngredient",
    "KbIngredientRecord",
    "KbMedicineIngredientRecord",
    "KbMedicineRecord",
    "KnowledgeIndex",
    "MatchResult",
    "MedicineCandidate",
    "NormalizedName",
    "canonicalize_ingredient",
    "canonicalize_many",
    "match_medicine",
    "normalize_name",
    "normalize_name_with_hint",
    "parse_name",
]