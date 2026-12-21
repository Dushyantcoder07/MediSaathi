"""Safety_Engine core: ``analyze(patient, medicines, kb) -> AnalysisResult``.

A pure, deterministic function. It sorts its inputs first, so the result does not depend
on input order (Requirement 15.1), and it never changes its inputs (Requirement 12.6).
It does not call an LLM, the network, or the database (Requirement 15.2).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from typing import Any, Iterable, Sequence

from app.frozen import to_pairs
from app.knowledge.types import KnowledgeSnapshot
from app.safety.checks.common import Draft
from app.safety.checks.exposure import check_duplicates
from app.safety.checks.quality import (
    check_identification,
    check_missing_and_ambiguous,
    check_prescription_conflicts,
    check_product_mismatch,
    coverage,
)
from app.safety.checks.rules import (
    check_allergies,
    check_conditions,
    check_dose_limits,
    check_interactions,
    check_monitoring,
)
from app.safety.types import (
    AnalysisResult,
    Finding,
    IngredientFact,
    MedicineFacts,
    PatientFacts,
    Severity,
    indicator_of,
)

_SEVERITY_RANK = {Severity.HIGH: 0, Severity.CAUTION: 1, Severity.INFORMATION: 2}


# ---------------------------------------------------------------------------
# Input normalisation
# ---------------------------------------------------------------------------


def _ingredient_sort_key(fact: IngredientFact) -> tuple:
    return (
        fact.canonical_id or "",
        fact.name_norm,
        str(fact.strength_value),
        fact.strength_unit or "",
        fact.basis or "",
        fact.provenance,
    )


def _sorted_inputs(
    patient: PatientFacts, medicines: Iterable[MedicineFacts]
) -> tuple[PatientFacts, tuple[MedicineFacts, ...]]:
    sorted_patient = replace(
        patient,
        allergies_norm=tuple(sorted(patient.allergies_norm)),
        conditions_norm=tuple(sorted(patient.conditions_norm)),
    )
    sorted_medicines = tuple(
        replace(m, ingredients=tuple(sorted(m.ingredients, key=_ingredient_sort_key)))
        for m in sorted(medicines, key=lambda m: m.id)
    )
    return sorted_patient, sorted_medicines


# ---------------------------------------------------------------------------
# Hashing and freezing
# ---------------------------------------------------------------------------


def _freeze(value: Any) -> Any:
    """Turn a value into hashable, JSON-friendly data: tuples, pairs, and strings."""
    if isinstance(value, dict):
        return to_pairs({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_freeze(v) for v in value]
        return tuple(sorted(items, key=repr)) if isinstance(value, (set, frozenset)) else tuple(items)
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return value


def _digest(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint(draft: Draft) -> str:
    """Stable ID from the type, sorted medicine IDs, ingredient, and rule ID (Req 16.4)."""
    return _digest(
        [draft.type.value, sorted(draft.medicine_ids), draft.ingredient or "", draft.rule_id]
    )


def _medicine_inputs(medicine: MedicineFacts) -> list:
    return [
        medicine.id,
        _freeze(medicine.units_per_dose),
        medicine.dose_unit,
        medicine.frequency_kind,
        medicine.frequency_text,
        _freeze(medicine.daily_units),
        medicine.strength_text,
        [
            [f.canonical_id, f.name_norm, _freeze(f.strength_value), f.strength_unit, f.basis]
            for f in medicine.ingredients
        ],
    ]


def inputs_hash(draft: Draft, by_id: dict[int, MedicineFacts]) -> str:
    """Hash of the dose, frequency, and strength values of the involved medicines."""
    return _digest(
        [draft.type.value]
        + [_medicine_inputs(by_id[i]) for i in sorted(draft.medicine_ids) if i in by_id]
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _finalise(draft: Draft, by_id: dict[int, MedicineFacts], dataset_label: str) -> Finding:
    return Finding(
        id=fingerprint(draft),
        inputs_hash=inputs_hash(draft, by_id),
        type=draft.type,
        severity=draft.severity,
        verification_required=draft.verification_required,
        indicator=indicator_of(draft.severity, draft.verification_required),
        medicine_ids=tuple(sorted(draft.medicine_ids)),
        ingredient=draft.ingredient,
        message_key=draft.message_key,
        params=_freeze(draft.params),
        explanation=draft.explanation,
        source=draft.source,
        dataset_label=dataset_label,
        details=_freeze(draft.details),
    )


def order_key(finding: Finding) -> tuple:
    """High priority first, then verification-required, then a stable order (Req 16.6)."""
    return (
        _SEVERITY_RANK[finding.severity],
        not finding.verification_required,
        finding.type.value,
        finding.medicine_ids,
        finding.id,
    )


def analyze(
    patient: PatientFacts,
    medicines: Sequence[MedicineFacts],
    kb: KnowledgeSnapshot,
) -> AnalysisResult:
    """Run every check over the active medicines and return ordered, traceable findings."""
    patient, meds = _sorted_inputs(patient, medicines)

    duplicate_drafts, duplicates_by_key = check_duplicates(meds, kb)
    drafts: list[Draft] = list(duplicate_drafts)
    drafts += check_dose_limits(patient, meds, kb, duplicates_by_key)
    drafts += check_interactions(meds, kb)
    drafts += check_monitoring(meds, kb)
    allergy_drafts, unchecked = check_allergies(patient, meds, kb)
    drafts += allergy_drafts
    drafts += check_conditions(patient, meds, kb)
    drafts += check_missing_and_ambiguous(meds)
    drafts += check_prescription_conflicts(meds)
    drafts += check_product_mismatch(meds, kb)
    drafts += check_identification(meds)

    by_id = {m.id: m for m in meds}
    findings: dict[str, Finding] = {}
    for draft in drafts:
        finding = _finalise(draft, by_id, kb.dataset_label)
        findings.setdefault(finding.id, finding)  # identical findings are reported once

    return AnalysisResult(
        findings=tuple(sorted(findings.values(), key=order_key)),
        coverage=coverage(meds, kb),
        unchecked_allergies=unchecked,
    )
