"""Shared helpers for the safety checks: drafts, term normalisation, and rule references.

Pure code. No database, network, or LLM access.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.knowledge.types import IngredientInfo, KnowledgeSnapshot, RuleRef
from app.safety.types import Explanation, FindingType, IngredientFact, MedicineFacts, Severity

RECOMMENDATION_KEY = "finding.recommendation.professional_review"


@dataclass
class Draft:
    """A finding before the core gives it a fingerprint, inputs hash, and indicator."""

    type: FindingType
    severity: Severity
    verification_required: bool
    medicine_ids: tuple[int, ...]
    message_key: str
    ingredient: str | None = None
    rule_id: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    explanation: Explanation = Explanation()
    source: str = ""
    details: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Term normalisation (allergies, conditions, names)
# ---------------------------------------------------------------------------


def _fold_word(word: str) -> str:
    """Fold a simple English plural so "penicillins" matches "penicillin"."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalize_term(value: str | None) -> str:
    """NFKC, case fold, punctuation to spaces, collapsed spaces, plural folding."""
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text)
    return " ".join(_fold_word(word) for word in text.split())


def terms_match(query: str, term: str) -> bool:
    """True when the normalised ``query`` equals ``term`` or appears in it as whole words."""
    q = normalize_term(query)
    t = normalize_term(term)
    if not q or not t:
        return False
    if q == t:
        return True
    return re.search(rf"(?:^| ){re.escape(q)}(?: |$)", t) is not None


# ---------------------------------------------------------------------------
# Ingredient keys and rule references
# ---------------------------------------------------------------------------


def ingredient_key(fact: IngredientFact) -> str:
    """Grouping key: canonical ID, or normalised text for an unmapped name (Req 10.8)."""
    if fact.canonical_id:
        return fact.canonical_id
    return "text:" + normalize_term(fact.name_norm)


def ingredient_index(kb: KnowledgeSnapshot) -> dict[str, IngredientInfo]:
    return {info.id: info for info in kb.ingredients}


def ingredient_label(fact: IngredientFact, index: dict[str, IngredientInfo]) -> str:
    if fact.canonical_id and fact.canonical_id in index:
        return index[fact.canonical_id].canonical_name
    return fact.name_norm


def medicine_refs(
    medicine: MedicineFacts, index: dict[str, IngredientInfo]
) -> dict[tuple[str, str], str]:
    """Rule references present in a medicine, mapped to the ingredient label behind each.

    Every mapped ingredient gives ``("ingredient", id)`` and one ``("class", c)`` per class.
    """
    refs: dict[tuple[str, str], str] = {}
    for fact in medicine.ingredients:
        if not fact.canonical_id:
            continue
        label = ingredient_label(fact, index)
        refs.setdefault(("ingredient", fact.canonical_id), label)
        info = index.get(fact.canonical_id)
        for cls in info.classes if info else ():
            refs.setdefault(("class", normalize_term(cls)), label)
    return refs


def ref_key(ref: RuleRef) -> tuple[str, str]:
    if ref.kind == "class":
        return ("class", normalize_term(ref.ref))
    return ("ingredient", ref.ref)


def mapped_ids(medicines: Iterable[MedicineFacts]) -> list[str]:
    return sorted(
        {fact.canonical_id for med in medicines for fact in med.ingredients if fact.canonical_id}
    )


def severity_of(value: str) -> Severity:
    try:
        return Severity(value)
    except ValueError:
        # An unknown stored severity is never downgraded silently; show it as caution.
        return Severity.CAUTION
