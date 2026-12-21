"""Pure resolver logic: name normalisation, medicine matching, canonical ingredients.

No database or network access. The service layer builds a :class:`KnowledgeIndex` and
passes it in.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from rapidfuzz import fuzz

from app.resolver.types import (
    CanonicalIngredient,
    KbMedicineRecord,
    KnowledgeIndex,
    MatchResult,
    MedicineCandidate,
    NormalizedName,
)

FUZZY_THRESHOLD = 70.0
MAX_CANDIDATES = 5

# A trailing strength such as "650", "650 mg", or "5ml". It is kept as a hint so that
# "Dolo 500" is not treated as an exact match for "Dolo 650".
_TRAILING_STRENGTH = re.compile(
    r"^(?P<base>.*?)\s+(?P<hint>\d+(?:[.,]\d+)?\s*(?:mcg|mg|g|ml|iu)?)$",
    re.IGNORECASE,
)
_HINT_PARTS = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(mcg|mg|g|ml|iu)?$", re.IGNORECASE)


def parse_name(value: str | None) -> NormalizedName:
    """Normalise a medicine or ingredient name (Requirement 7.1).

    Unicode NFKC, case folding, punctuation to spaces, collapsed whitespace. A trailing
    strength number is returned separately as a hint.
    """
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text)
    text = " ".join(text.split())
    if not text:
        return NormalizedName("", "", None)
    match = _TRAILING_STRENGTH.match(text)
    if match is None:
        return NormalizedName(text, text, None)
    base = match.group("base").strip()
    hint = " ".join(match.group("hint").split())
    if not base:
        return NormalizedName(text, text, None)
    return NormalizedName(text, base, hint)


def normalize_name(value: str | None) -> str:
    """Return the normalised form of a name, keeping any trailing strength."""
    return parse_name(value).text


def normalize_name_with_hint(value: str | None) -> tuple[str, str | None]:
    """Return the normalised name without a trailing strength, plus that strength."""
    parsed = parse_name(value)
    return parsed.base, parsed.strength_hint


def _hint_parts(hint: str) -> tuple[Decimal, str] | None:
    match = _HINT_PARTS.match(hint.strip())
    if match is None:
        return None
    try:
        number = Decimal(match.group(1).replace(",", "."))
    except InvalidOperation:
        return None
    return number, (match.group(2) or "").casefold()


def _same_strength(first: str, second: str) -> bool:
    """True when two hints describe the same amount (a missing unit is a wildcard)."""
    a = _hint_parts(first)
    b = _hint_parts(second)
    if a is None or b is None:
        return first.strip().casefold() == second.strip().casefold()
    number_a, unit_a = a
    number_b, unit_b = b
    if number_a != number_b:
        return False
    return not unit_a or not unit_b or unit_a == unit_b


def _exact_name_match(left: NormalizedName, right: NormalizedName) -> bool:
    if not left.text or not right.text:
        return False
    if left.text == right.text:
        return True
    if left.base != right.base:
        return False
    # One side has a strength and the other does not: "Dolo" matches "Dolo 650".
    if left.strength_hint is None or right.strength_hint is None:
        return left.strength_hint != right.strength_hint
    return _same_strength(left.strength_hint, right.strength_hint)


def _record_names(record: KbMedicineRecord) -> tuple[str, ...]:
    return tuple(name for name in (record.brand_name, record.generic_name) if name)


def _candidate(record: KbMedicineRecord, score: float) -> MedicineCandidate:
    return MedicineCandidate(
        kb_medicine_id=record.id,
        brand_name=record.brand_name,
        manufacturer=record.manufacturer,
        generic_name=record.generic_name,
        dosage_form=record.dosage_form,
        score=round(score, 1),
    )


def match_medicine(
    name: str | None,
    brand: str | None,
    manufacturer: str | None,
    kb: KnowledgeIndex,
) -> MatchResult:
    """Match a confirmed medicine against knowledge base records.

    Exactly one record with an equal normalised brand or generic name is an ``exact``
    match and may be linked automatically. Approximate matches at or above 70 are
    returned as ``candidates`` and are never linked without the User (Requirements
    7.2 and 7.3). ``manufacturer`` is accepted for the caller's convenience and to
    keep the signature stable; name matching decides the result.
    """
    del manufacturer  # matching is by name; the knowledge base manufacturer is shown to the User
    if isinstance(kb, (list, tuple)):
        kb = KnowledgeIndex(medicines=tuple(kb))
    inputs = [parse_name(value) for value in (name, brand) if value and value.strip()]
    inputs = [parsed for parsed in inputs if parsed.text]
    if not inputs:
        return MatchResult("unidentified")

    exact: list[KbMedicineRecord] = []
    for record in kb.medicines:
        record_names = [parse_name(value) for value in _record_names(record)]
        if any(
            _exact_name_match(given, candidate)
            for given in inputs
            for candidate in record_names
        ):
            exact.append(record)

    full_exact = [
        record
        for record in exact
        if any(
            given.text == candidate.text
            for given in inputs
            for candidate in (parse_name(value) for value in _record_names(record))
        )
    ]
    if len(full_exact) == 1:
        return MatchResult("exact", (_candidate(full_exact[0], 100.0),))
    if len(full_exact) > 1:
        return MatchResult(
            "candidates",
            tuple(
                _candidate(record, 100.0)
                for record in sorted(full_exact, key=lambda r: r.id)
            ),
        )
    # Only strength-assisted matches (for example "Dolo" against "Dolo 650").
    if len(exact) == 1:
        return MatchResult("exact", (_candidate(exact[0], 100.0),))
    if len(exact) > 1:
        return MatchResult(
            "candidates",
            tuple(_candidate(record, 100.0) for record in sorted(exact, key=lambda r: r.id)),
        )

    scored: list[tuple[float, int, KbMedicineRecord]] = []
    for record in kb.medicines:
        score = 0.0
        for given in inputs:
            for candidate_name in _record_names(record):
                candidate = parse_name(candidate_name)
                score = max(score, fuzz.ratio(given.text, candidate.text))
        if score >= FUZZY_THRESHOLD:
            scored.append((score, record.id, record))
    scored.sort(key=lambda row: (-row[0], row[1]))
    if not scored:
        return MatchResult("unidentified")
    return MatchResult(
        "candidates",
        tuple(_candidate(record, score) for score, _id, record in scored[:MAX_CANDIDATES]),
    )


def _ingredient_lookup(kb: KnowledgeIndex) -> dict[str, set[str]]:
    lookup: dict[str, set[str]] = {}
    for ingredient in kb.ingredients:
        for name in (ingredient.canonical_name, *ingredient.synonyms):
            key = normalize_name(name)
            if key:
                lookup.setdefault(key, set()).add(ingredient.id)
    return lookup


def canonicalize_ingredient(name: str, kb: KnowledgeIndex) -> CanonicalIngredient:
    """Map an ingredient name to one canonical ingredient through the synonym list.

    A name that maps to no ingredient, or to several, is kept exactly as written and
    marked unmapped (Requirements 7.8 and 7.9). Calling this on an already canonical
    name returns the same ingredient, so it is idempotent.
    """
    lookup = _ingredient_lookup(kb)
    key = normalize_name(name)
    matches = lookup.get(key, set()) if key else set()
    if len(matches) != 1:
        return CanonicalIngredient(name=name, ingredient_id=None, mapped=False)
    ingredient_id = next(iter(matches))
    ingredient = next(item for item in kb.ingredients if item.id == ingredient_id)
    return CanonicalIngredient(
        name=ingredient.canonical_name, ingredient_id=ingredient_id, mapped=True
    )


def canonicalize_many(names: list[str], kb: KnowledgeIndex) -> list[CanonicalIngredient]:
    return [canonicalize_ingredient(name, kb) for name in names]