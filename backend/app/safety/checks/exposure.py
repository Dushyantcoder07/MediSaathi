"""Cumulative daily exposure and duplicate ingredient detection (Requirements 7.7, 10).

Amounts are calculated with ``Decimal`` in milligrams. A calculation that cannot be made
exactly returns a reason code instead of a guess (Requirement 10.4).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.knowledge.types import IngredientInfo, KnowledgeSnapshot
from app.safety.checks.common import (
    Draft,
    ingredient_index,
    ingredient_key,
    ingredient_label,
)
from app.safety.types import FindingType, IngredientFact, MedicineFacts, Severity

# Mass units converted to milligrams.
_MG_FACTOR = {
    "mcg": Decimal("0.001"),
    "µg": Decimal("0.001"),
    "ug": Decimal("0.001"),
    "microgram": Decimal("0.001"),
    "mg": Decimal(1),
    "milligram": Decimal(1),
    "g": Decimal(1000),
    "gm": Decimal(1000),
    "gram": Decimal(1000),
}

# Dose units for which a per-unit strength is meaningful. ``None`` is a bare number such
# as "1", which on a prescription means one tablet or capsule.
_UNIT_DOSE_UNITS = {None, "tablet", "capsule", "unit", "sachet", "patch", "injection"}
_ML_DOSE_UNITS = {"ml"}

# Reason codes for a calculation that could not be made.
REASON_NO_DAILY_UNITS = "daily_units_unknown"
REASON_NO_STRENGTH = "strength_missing"
REASON_UNIT = "unit_not_convertible"
REASON_BASIS = "dose_unit_does_not_match_strength_basis"


@dataclass(frozen=True)
class Exposure:
    """Daily amount of one ingredient from one medicine, in mg, or the reason it is unknown."""

    medicine_id: int
    amount_mg: Decimal | None
    reason: str | None = None


def to_mg(value: Decimal | None, unit: str | None) -> Decimal | None:
    """Convert a mass to milligrams, or None when the unit is not a mass unit."""
    if value is None or unit is None:
        return None
    factor = _MG_FACTOR.get(unit.strip().casefold())
    return None if factor is None else value * factor


def _dose_unit(unit: str | None) -> str | None:
    return unit.strip().casefold() if unit and unit.strip() else None


def medicine_exposure(medicine: MedicineFacts, fact: IngredientFact) -> Exposure:
    """Daily mg of ``fact`` from ``medicine``: strength in mg × daily units."""
    if medicine.daily_units is None:
        return Exposure(medicine.id, None, REASON_NO_DAILY_UNITS)
    if fact.strength_value is None:
        return Exposure(medicine.id, None, REASON_NO_STRENGTH)
    strength_mg = to_mg(fact.strength_value, fact.strength_unit)
    if strength_mg is None:
        return Exposure(medicine.id, None, REASON_UNIT)
    dose_unit = _dose_unit(medicine.dose_unit)
    basis = (fact.basis or "").strip().casefold()
    if basis == "per_ml":
        if dose_unit not in _ML_DOSE_UNITS:
            return Exposure(medicine.id, None, REASON_BASIS)
    elif basis in ("", "per_unit"):
        if dose_unit not in _UNIT_DOSE_UNITS:
            return Exposure(medicine.id, None, REASON_BASIS)
    else:
        return Exposure(medicine.id, None, REASON_BASIS)
    return Exposure(medicine.id, strength_mg * medicine.daily_units)


def exposures_by_key(
    medicines: tuple[MedicineFacts, ...],
) -> dict[str, list[Exposure]]:
    """Every medicine's daily exposure per ingredient key, medicines in ID order."""
    result: dict[str, list[Exposure]] = {}
    for medicine in medicines:
        for fact in medicine.ingredients:
            result.setdefault(ingredient_key(fact), []).append(medicine_exposure(medicine, fact))
    return result


def total_exposure(exposures: list[Exposure]) -> tuple[Decimal | None, tuple[str, ...]]:
    """Sum of the exposures, or None with the sorted reason codes when any is unknown."""
    reasons = tuple(sorted({e.reason for e in exposures if e.amount_mg is None and e.reason}))
    if reasons:
        return None, reasons
    return sum((e.amount_mg for e in exposures if e.amount_mg is not None), Decimal(0)), ()


def format_mg(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _labels(
    medicines: tuple[MedicineFacts, ...], index: dict[str, IngredientInfo]
) -> dict[str, str]:
    labels: dict[str, str] = {}
    for medicine in medicines:
        for fact in medicine.ingredients:
            labels.setdefault(ingredient_key(fact), ingredient_label(fact, index))
    return labels


def duplicate_groups(medicines: tuple[MedicineFacts, ...]) -> dict[str, tuple[int, ...]]:
    """Ingredient key to the IDs of the two or more medicines that contain it (Req 10.1, 10.2)."""
    groups: dict[str, set[int]] = {}
    for medicine in medicines:
        for fact in medicine.ingredients:
            groups.setdefault(ingredient_key(fact), set()).add(medicine.id)
    return {key: tuple(sorted(ids)) for key, ids in sorted(groups.items()) if len(ids) >= 2}


def check_duplicates(
    medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> tuple[list[Draft], dict[str, Draft]]:
    """Duplicate-ingredient drafts, plus the same drafts by key for dose-limit escalation."""
    index = ingredient_index(kb)
    labels = _labels(medicines, index)
    by_id = {medicine.id: medicine for medicine in medicines}
    exposures = exposures_by_key(medicines)
    drafts: list[Draft] = []
    by_key: dict[str, Draft] = {}
    for key, ids in duplicate_groups(medicines).items():
        group_exposures = [e for e in exposures[key] if e.medicine_id in ids]
        total, reasons = total_exposure(group_exposures)
        involved = [by_id[i] for i in ids]
        details = {
            "medicines": tuple(
                (("id", m.id), ("name", m.display_name),
                 ("prescription_id", m.prescription_id), ("doctor", m.doctor or ""))
                for m in involved
            ),
            "exposure_calculated": total is not None,
        }
        params: dict = {
            "ingredient": labels[key],
            "medicines": tuple(m.display_name for m in involved),
        }
        if total is not None:
            details["total_daily_mg"] = format_mg(total)
            params["total_daily_mg"] = format_mg(total)
        else:
            details["not_calculated_reasons"] = reasons
        draft = Draft(
            type=FindingType.DUPLICATE_INGREDIENT,
            severity=Severity.CAUTION,
            verification_required=total is None,
            medicine_ids=ids,
            ingredient=labels[key],
            rule_id=key,
            message_key="finding.duplicate_ingredient.title",
            params=params,
            details=details,
        )
        drafts.append(draft)
        by_key[key] = draft
    return drafts, by_key
