"""Information-quality checks and the coverage summary.

Missing, ambiguous, and conflicting information (Requirement 12), product mismatch
(Requirements 7.5, 8.17), unidentified medicines and unmapped ingredients (7.4, 8.18),
and the list of ingredients that no rule covers.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from itertools import combinations

from app.knowledge.types import KnowledgeSnapshot
from app.safety.checks.common import (
    Draft,
    ingredient_index,
    normalize_term,
    ref_key,
    terms_match,
)
from app.safety.checks.exposure import to_mg
from app.safety.types import Coverage, FindingType, MedicineFacts, Severity

_AMBIGUOUS_KINDS = {"unknown", "as_needed"}
_PRESCRIPTION = "Prescription"
_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mcg|µg|ug|mg|gm|g|ml|iu|%)?", re.IGNORECASE)
_SPLIT = re.compile(r"\s*(?:\+|,|/|&|\band\b|\bwith\b)\s*", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Missing and ambiguous information (Requirements 12.1, 12.2)
# ---------------------------------------------------------------------------


def _strength_known(medicine: MedicineFacts) -> bool:
    if medicine.strength_text and medicine.strength_text.strip():
        return True
    return bool(medicine.ingredients) and all(
        fact.strength_value is not None for fact in medicine.ingredients
    )


def _frequency_given(medicine: MedicineFacts) -> bool:
    if medicine.frequency_kind not in _AMBIGUOUS_KINDS:
        return True
    return medicine.frequency_kind == "as_needed" or bool(
        medicine.frequency_text and medicine.frequency_text.strip()
    )


def missing_fields(medicine: MedicineFacts) -> tuple[str, ...]:
    missing: list[str] = []
    if not _strength_known(medicine):
        missing.append("strength")
    # A pattern such as 1-0-1 already states the quantity for each slot.
    if medicine.units_per_dose is None and medicine.frequency_kind != "pattern":
        missing.append("dose_quantity")
    if not _frequency_given(medicine):
        missing.append("frequency")
    if not medicine.duration_known:
        missing.append("duration")
    return tuple(missing)


def check_missing_and_ambiguous(medicines: tuple[MedicineFacts, ...]) -> list[Draft]:
    drafts: list[Draft] = []
    for medicine in medicines:
        missing = missing_fields(medicine)
        if missing:
            drafts.append(
                Draft(
                    type=FindingType.MISSING_INFORMATION,
                    severity=Severity.CAUTION,
                    verification_required=True,
                    medicine_ids=(medicine.id,),
                    rule_id="missing",
                    message_key="finding.missing_information.title",
                    params={"medicine": medicine.display_name, "fields": missing},
                )
            )
        # Ambiguous: frequency given but no definite number of doses per day. Missing
        # frequency or dose is already reported above, so it is not repeated here.
        reason = None
        if medicine.frequency_kind == "as_needed":
            reason = "as_needed"
        elif "frequency" not in missing and "dose_quantity" not in missing and (
            medicine.daily_units is None
        ):
            reason = "doses_per_day_unknown"
        if reason is not None:
            drafts.append(
                Draft(
                    type=FindingType.AMBIGUOUS_INFORMATION,
                    severity=Severity.CAUTION,
                    verification_required=True,
                    medicine_ids=(medicine.id,),
                    rule_id="ambiguous",
                    message_key="finding.ambiguous_information.title",
                    params={
                        "medicine": medicine.display_name,
                        "frequency": medicine.frequency_text or "",
                        "reason": reason,
                    },
                    details={"excluded_from_exposure": True},
                )
            )
    return drafts


# ---------------------------------------------------------------------------
# Prescription conflict (Requirement 12.5)
# ---------------------------------------------------------------------------


def _frequency_signature(medicine: MedicineFacts) -> str:
    return normalize_term(medicine.frequency_text) or medicine.frequency_kind


def check_prescription_conflicts(medicines: tuple[MedicineFacts, ...]) -> list[Draft]:
    """Same knowledge base record in two prescriptions with different dose or frequency."""
    by_record: dict[int, list[MedicineFacts]] = {}
    for medicine in medicines:
        if medicine.kb_medicine_id is not None:
            by_record.setdefault(medicine.kb_medicine_id, []).append(medicine)
    drafts: list[Draft] = []
    for record_id, group in sorted(by_record.items()):
        conflicting: set[int] = set()
        for first, second in combinations(group, 2):
            if first.prescription_id == second.prescription_id:
                continue
            if (
                first.daily_units != second.daily_units
                or first.units_per_dose != second.units_per_dose
                or _frequency_signature(first) != _frequency_signature(second)
            ):
                conflicting.update((first.id, second.id))
        if not conflicting:
            continue
        involved = [m for m in group if m.id in conflicting]
        drafts.append(
            Draft(
                type=FindingType.PRESCRIPTION_CONFLICT,
                severity=Severity.CAUTION,
                verification_required=True,
                medicine_ids=tuple(sorted(conflicting)),
                rule_id=f"kb:{record_id}",
                message_key="finding.prescription_conflict.title",
                params={"medicines": tuple(m.display_name for m in involved)},
                details={
                    "entries": tuple(
                        (
                            ("id", m.id),
                            ("prescription_id", m.prescription_id),
                            ("doctor", m.doctor or ""),
                            ("dose", "" if m.units_per_dose is None else str(m.units_per_dose)),
                            ("frequency", m.frequency_text or ""),
                        )
                        for m in involved
                    )
                },
            )
        )
    return drafts


# ---------------------------------------------------------------------------
# Product mismatch (Requirements 7.5, 8.17)
# ---------------------------------------------------------------------------


def _amounts(text: str | None) -> tuple[tuple[Decimal, str], ...] | None:
    """Amounts in a strength text, mass units in mg. None when no number is present."""
    if not text:
        return None
    found: list[tuple[Decimal, str]] = []
    for number, unit in _AMOUNT.findall(text):
        try:
            value = Decimal(number.replace(",", "."))
        except InvalidOperation:
            continue
        unit = (unit or "").casefold()
        mg = to_mg(value, unit) if unit else None
        found.append((mg, "mg") if mg is not None else (value, unit))
    if not found:
        return None
    return tuple(sorted((v.normalize(), u) for v, u in found))


def _same_amounts(first: str | None, second: str | None) -> bool | None:
    """True or False when both texts carry amounts; None when they cannot be compared."""
    a, b = _amounts(first), _amounts(second)
    if a is None or b is None:
        return None
    # A unit missing on one side is a wildcard ("500" equals "500 mg").
    if len(a) != len(b):
        return False
    return all(
        va == vb and (not ua or not ub or ua == ub) for (va, ua), (vb, ub) in zip(a, b)
    )


def _rx_ingredient_parts(text: str | None) -> list[str]:
    if not text:
        return []
    parts = []
    for part in _SPLIT.split(text):
        name = _AMOUNT.sub(" ", part)
        name = normalize_term(name)
        if name:
            parts.append(name)
    return parts


def check_product_mismatch(
    medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> list[Draft]:
    index = ingredient_index(kb)
    drafts: list[Draft] = []
    for medicine in medicines:
        confirmed = [f for f in medicine.ingredients if f.provenance != _PRESCRIPTION]

        # Strength: the prescription text against the confirmed strength text, or else
        # against the confirmed ingredient strengths.
        confirmed_strength = medicine.strength_text
        if not confirmed_strength or confirmed_strength == medicine.rx_strength_text:
            parts = [
                f"{format(f.strength_value.normalize(), 'f')} {f.strength_unit or ''}".strip()
                for f in confirmed
                if f.strength_value is not None
            ]
            confirmed_strength = " + ".join(parts) if parts else None
        if medicine.rx_strength_text and confirmed_strength:
            same = _same_amounts(medicine.rx_strength_text, confirmed_strength)
            if same is False:
                drafts.append(
                    _mismatch(medicine, "strength", medicine.rx_strength_text, confirmed_strength)
                )

        # Ingredient: every ingredient written on the prescription must be among the
        # confirmed ingredients, by canonical name, synonym, or written name.
        if medicine.rx_ingredient_text and confirmed:
            names: list[str] = []
            for fact in confirmed:
                names.append(fact.name_norm)
                info = index.get(fact.canonical_id or "")
                if info is not None:
                    names.extend((info.canonical_name, *info.synonyms))
            missing = [
                part
                for part in _rx_ingredient_parts(medicine.rx_ingredient_text)
                if not any(terms_match(part, name) or terms_match(name, part) for name in names)
            ]
            if missing:
                confirmed_text = ", ".join(
                    index[f.canonical_id].canonical_name
                    if f.canonical_id in index
                    else f.name_norm
                    for f in confirmed
                )
                drafts.append(
                    _mismatch(
                        medicine, "active_ingredient", medicine.rx_ingredient_text, confirmed_text
                    )
                )
    return drafts


def _mismatch(medicine: MedicineFacts, field: str, rx_value: str, confirmed: str) -> Draft:
    return Draft(
        type=FindingType.PRODUCT_MISMATCH,
        severity=Severity.CAUTION,
        verification_required=True,
        medicine_ids=(medicine.id,),
        rule_id=f"mismatch:{field}",
        message_key="finding.product_mismatch.title",
        params={
            "medicine": medicine.display_name,
            "field": field,
            "prescription_value": rx_value,
            "confirmed_value": confirmed,
        },
    )


# ---------------------------------------------------------------------------
# Unidentified medicines and unmapped ingredients (Requirements 7.4, 8.18, 11.5)
# ---------------------------------------------------------------------------


def check_identification(medicines: tuple[MedicineFacts, ...]) -> list[Draft]:
    drafts: list[Draft] = []
    for medicine in medicines:
        if medicine.unidentified or not medicine.ingredients:
            drafts.append(
                Draft(
                    type=FindingType.UNIDENTIFIED_MEDICINE,
                    severity=Severity.INFORMATION,
                    verification_required=True,
                    medicine_ids=(medicine.id,),
                    rule_id="unidentified",
                    message_key="finding.unidentified_medicine.title",
                    params={
                        "medicine": medicine.display_name,
                        "incomplete_checks": ("duplicate", "interaction", "dose_limit"),
                    },
                )
            )
            continue
        seen: set[str] = set()
        for fact in medicine.ingredients:
            if fact.canonical_id or fact.name_norm in seen:
                continue
            seen.add(fact.name_norm)
            drafts.append(
                Draft(
                    type=FindingType.UNMAPPED_INGREDIENT,
                    severity=Severity.INFORMATION,
                    verification_required=True,
                    medicine_ids=(medicine.id,),
                    ingredient=fact.name_norm,
                    rule_id="unmapped:" + normalize_term(fact.name_norm),
                    message_key="finding.unmapped_ingredient.title",
                    params={
                        "medicine": medicine.display_name,
                        "ingredient": fact.name_norm,
                        "incomplete_checks": ("interaction", "dose_limit"),
                    },
                )
            )
    return drafts


# ---------------------------------------------------------------------------
# Coverage summary
# ---------------------------------------------------------------------------


def coverage(medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot) -> Coverage:
    index = ingredient_index(kb)
    present = sorted(
        {f.canonical_id for m in medicines for f in m.ingredients if f.canonical_id}
    )
    with_limit = {rule.ingredient_id for rule in kb.dose_limits}
    rule_refs = {ref_key(rule.a) for rule in kb.interaction_rules} | {
        ref_key(rule.b) for rule in kb.interaction_rules
    }

    def name(ingredient_id: str) -> str:
        return index[ingredient_id].canonical_name if ingredient_id in index else ingredient_id

    def has_interaction_rule(ingredient_id: str) -> bool:
        if ("ingredient", ingredient_id) in rule_refs:
            return True
        info = index.get(ingredient_id)
        return info is not None and any(
            ("class", normalize_term(cls)) in rule_refs for cls in info.classes
        )

    return Coverage(
        ingredients_without_dose_limit=tuple(
            sorted(name(i) for i in present if i not in with_limit)
        ),
        ingredients_without_interaction_rules=tuple(
            sorted(name(i) for i in present if not has_interaction_rule(i))
        ),
    )
