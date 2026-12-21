"""Safety service: build facts from the database, run the pure core, store the run, and keep
issue review state (Requirements 1.8, 5.8, 15.7, 15.8, 16).

No function here changes a medicine because of a finding (Requirement 15.7).
"""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError, ErrorCode
from app.knowledge import service as knowledge_service
from app.models import (
    ConfirmedMedicine,
    IssueReview,
    PatientProfile,
    PrescriptionItem,
    SafetyRun,
)
from app.models.common import utcnow
from app.regimen import (
    daily_units,
    make_fixed_times,
    make_interval,
    make_pattern,
    make_times_per_day,
)
from app.regimen.types import FrequencySpec
from app.resolver import service as resolver_service
from app.resolver.core import canonicalize_ingredient, normalize_name
from app.safety.checks.common import normalize_term
from app.safety.core import analyze
from app.safety.types import AnalysisResult, Finding, IngredientFact, MedicineFacts, PatientFacts
from app.schemas.safety import CoverageRead, FindingRead, SafetyAnalysisResponse

_PRESCRIPTION = "Prescription"
_SPLIT = re.compile(r"\s*(?:\+|,|/|&|\band\b|\bwith\b)\s*", re.IGNORECASE)
_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mcg|µg|ug|mg|gm|g|iu)\b", re.IGNORECASE)
_PER_ML = re.compile(r"/\s*(?:\d+(?:[.,]\d+)?\s*)?ml\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Building facts
# ---------------------------------------------------------------------------


def patient_facts(profile: PatientProfile) -> PatientFacts:
    return PatientFacts(
        age=profile.age,
        weight_kg=profile.weight_kg,
        allergies_norm=tuple(
            sorted({normalize_term(a) for a in profile.allergies or () if normalize_term(a)})
        ),
        conditions_norm=tuple(
            sorted({normalize_term(c) for c in profile.conditions or () if normalize_term(c)})
        ),
    )


def _frequency_spec(medicine: ConfirmedMedicine) -> FrequencySpec | None:
    kind = medicine.frequency_kind
    try:
        if kind == "pattern" and medicine.pattern:
            return make_pattern(Decimal(str(v)) for v in medicine.pattern)
        if kind == "times_per_day" and medicine.doses_per_day:
            return make_times_per_day(int(medicine.doses_per_day))
        if kind == "fixed_times" and medicine.fixed_times:
            return make_fixed_times(medicine.fixed_times)
        if kind == "interval" and medicine.interval_hours:
            return make_interval(int(medicine.interval_hours))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return None


def _daily_units(medicine: ConfirmedMedicine) -> Decimal | None:
    spec = _frequency_spec(medicine)
    if spec is None:
        return None
    quantity = Decimal(str(medicine.units_per_dose)) if medicine.units_per_dose is not None else None
    return daily_units(spec, quantity)


def _item_field(item: PrescriptionItem | None, name: str) -> tuple[str | None, str | None]:
    """Value and provenance of one item field, or (None, None)."""
    if item is None:
        return None, None
    raw = (item.fields or {}).get(name)
    if not isinstance(raw, dict):
        return None, None
    value = raw.get("value")
    value = value.strip() if isinstance(value, str) and value.strip() else None
    return value, raw.get("provenance")


def _strength_parts(text: str | None) -> list[tuple[Decimal, str]]:
    found = []
    for number, unit in _AMOUNT.findall(text or ""):
        try:
            found.append((Decimal(number.replace(",", ".")), unit.casefold()))
        except InvalidOperation:
            continue
    return found


def _text_ingredients(
    names_text: str, strength_text: str | None, provenance: str, index
) -> tuple[IngredientFact, ...]:
    """Ingredients written as text, mapped through the synonym list (Requirement 7.8)."""
    names = [
        re.sub(r"\d+(?:[.,]\d+)?\s*(?:mcg|µg|ug|mg|gm|g|ml|iu)?\b", " ", part, flags=re.I).strip()
        for part in _SPLIT.split(names_text)
    ]
    names = [n for n in names if normalize_name(n)]
    amounts = _strength_parts(strength_text)
    # A strength is attached only when it lines up one to one with the names.
    paired = len(amounts) == len(names)
    basis = "per_ml" if _PER_ML.search(strength_text or "") else "per_unit"
    facts = []
    for position, name in enumerate(names):
        canonical = canonicalize_ingredient(name, index)
        value, unit = amounts[position] if paired else (None, None)
        facts.append(
            IngredientFact(
                canonical_id=canonical.ingredient_id,
                name_norm=normalize_name(canonical.name if canonical.mapped else name),
                strength_value=value,
                strength_unit=unit,
                basis=basis if value is not None else None,
                provenance=provenance,
            )
        )
    return tuple(facts)


def medicine_facts(
    session: Session, medicine: ConfirmedMedicine, index
) -> MedicineFacts:
    item = session.get(PrescriptionItem, medicine.item_id) if medicine.item_id else None
    strength_value, _ = _item_field(item, "strength")
    strength_text = strength_value or medicine.rx_strength_text

    if medicine.ingredients:
        ingredients = tuple(
            IngredientFact(
                canonical_id=row.canonical_ingredient_id or None,
                name_norm=normalize_name(row.name_raw),
                strength_value=row.strength_value,
                strength_unit=row.strength_unit,
                basis=row.strength_basis,
                provenance=row.provenance or "",
            )
            for row in medicine.ingredients
        )
    else:
        # No knowledge base link: use the confirmed item value (pack scan, web lookup, or
        # the User), then the text written on the prescription.
        item_ingredient, item_provenance = _item_field(item, "active_ingredient")
        if item_ingredient:
            ingredients = _text_ingredients(
                item_ingredient, strength_text, item_provenance or _PRESCRIPTION, index
            )
        elif medicine.rx_ingredient_text:
            ingredients = _text_ingredients(
                medicine.rx_ingredient_text, medicine.rx_strength_text, _PRESCRIPTION, index
            )
        else:
            ingredients = ()

    return MedicineFacts(
        id=medicine.id,
        display_name=medicine.display_name,
        brand_norm=normalize_name(medicine.brand_name or medicine.display_name),
        prescription_id=medicine.prescription_id,
        doctor=medicine.doctor_name,
        kb_medicine_id=medicine.kb_medicine_id,
        ingredients=ingredients,
        daily_units=_daily_units(medicine),
        dose_unit=medicine.dose_unit,
        frequency_kind=medicine.frequency_kind or "unknown",
        duration_known=bool(medicine.duration_ongoing or medicine.duration_days),
        strength_text=strength_text,
        rx_strength_text=medicine.rx_strength_text,
        rx_ingredient_text=medicine.rx_ingredient_text,
        monitoring_note=medicine.monitoring_note,
        special_instructions=medicine.special_instructions,
        unidentified=medicine.kb_medicine_id is None and not ingredients,
        units_per_dose=(
            Decimal(str(medicine.units_per_dose)) if medicine.units_per_dose is not None else None
        ),
        frequency_text=medicine.frequency_text,
    )


def _active_medicines(session: Session, profile_id: int) -> list[ConfirmedMedicine]:
    # Inactive medicines are excluded from new calculations (Requirement 5.8).
    return list(
        session.execute(
            select(ConfirmedMedicine)
            .options(selectinload(ConfirmedMedicine.ingredients))
            .where(ConfirmedMedicine.profile_id == profile_id, ConfirmedMedicine.active.is_(True))
            .order_by(ConfirmedMedicine.id)
        ).scalars()
    )


# ---------------------------------------------------------------------------
# Serialising results
# ---------------------------------------------------------------------------


def _is_pairs(value: Any) -> bool:
    return (
        isinstance(value, tuple)
        and len(value) > 0
        and all(isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) for v in value)
    )


def thaw(value: Any) -> Any:
    """Turn frozen pairs and tuples back into JSON dicts and lists."""
    if _is_pairs(value):
        return {k: thaw(v) for k, v in value}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return value


def finding_to_json(finding: Finding) -> dict:
    return {
        "id": finding.id,
        "inputs_hash": finding.inputs_hash,
        "type": finding.type.value,
        "severity": finding.severity.value,
        "verification_required": finding.verification_required,
        "indicator": finding.indicator.value,
        "medicine_ids": list(finding.medicine_ids),
        "ingredient": finding.ingredient,
        "message_key": finding.message_key,
        "params": thaw(finding.params) if finding.params else {},
        "explanation": {"en": finding.explanation.en, "hi": finding.explanation.hi},
        "source": finding.source,
        "dataset_label": finding.dataset_label,
        "details": thaw(finding.details) if finding.details else {},
    }


def _result_hash(result: AnalysisResult) -> str:
    text = "|".join(f"{f.id}:{f.inputs_hash}" for f in result.findings)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Running the analysis
# ---------------------------------------------------------------------------


def _profile_or_404(session: Session, profile_id: int) -> PatientProfile:
    profile = session.get(PatientProfile, profile_id)
    if profile is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    return profile


def run_analysis(session: Session, profile_id: int) -> AnalysisResult:
    """Build the facts and run the pure core. Reads only."""
    profile = _profile_or_404(session, profile_id)
    index = resolver_service.build_knowledge_index(session)
    medicines = [medicine_facts(session, m, index) for m in _active_medicines(session, profile_id)]
    return analyze(patient_facts(profile), medicines, knowledge_service.build_snapshot(session))


def recompute_for_profile(session: Session, profile_id: int) -> SafetyRun:
    """Recompute, store the run, and reconcile reviews. Flushes; the caller commits.

    A review is kept only when its finding still exists with the same inputs hash;
    otherwise it is removed and the issue is Open again (Requirements 16.4, 16.5).
    """
    result = run_analysis(session, profile_id)
    dataset = knowledge_service.get_dataset(session)
    session.execute(delete(SafetyRun).where(SafetyRun.profile_id == profile_id))
    allergies = {
        normalize_term(a): a for a in (session.get(PatientProfile, profile_id).allergies or ())
    }
    run = SafetyRun(
        profile_id=profile_id,
        computed_at=utcnow(),
        dataset_version=dataset.version if dataset else None,
        findings=[finding_to_json(f) for f in result.findings],
        coverage={
            "ingredients_without_dose_limit": list(result.coverage.ingredients_without_dose_limit),
            "ingredients_without_interaction_rules": list(
                result.coverage.ingredients_without_interaction_rules
            ),
            "unchecked_allergies": [allergies.get(a, a) for a in result.unchecked_allergies],
        },
        inputs_hash=_result_hash(result),
    )
    session.add(run)

    current = {f.id: f.inputs_hash for f in result.findings}
    reviews = session.execute(
        select(IssueReview).where(
            IssueReview.profile_id == profile_id, IssueReview.kind == "safety"
        )
    ).scalars()
    for review in reviews:
        if current.get(review.fingerprint) != review.inputs_hash:
            session.delete(review)
    session.flush()
    return run


def latest_run(session: Session, profile_id: int) -> SafetyRun | None:
    return session.execute(
        select(SafetyRun)
        .where(SafetyRun.profile_id == profile_id)
        .order_by(SafetyRun.computed_at.desc(), SafetyRun.id.desc())
    ).scalars().first()


def _reviews(session: Session, profile_id: int) -> dict[str, IssueReview]:
    rows = session.execute(
        select(IssueReview).where(
            IssueReview.profile_id == profile_id, IssueReview.kind == "safety"
        )
    ).scalars()
    return {row.fingerprint: row for row in rows}


def get_analysis(session: Session, profile_id: int) -> SafetyAnalysisResponse:
    """The stored analysis with review state. ``not_checked`` when it never ran."""
    _profile_or_404(session, profile_id)
    run = latest_run(session, profile_id)
    if run is None:
        return SafetyAnalysisResponse(
            status="not_checked", dataset_label=knowledge_service.get_dataset_label(session) or None
        )
    reviews = _reviews(session, profile_id)
    findings = []
    for data in run.findings or []:
        review = reviews.get(data["id"])
        reviewed = review is not None and review.inputs_hash == data["inputs_hash"]
        findings.append(
            FindingRead(
                **data,
                state="reviewed" if reviewed else "open",
                reviewed_at=review.reviewed_at if reviewed else None,
                review_note=review.note if reviewed else None,
            )
        )
    coverage = run.coverage or {}
    return SafetyAnalysisResponse(
        status="checked",
        dataset_label=(findings[0].dataset_label if findings else None)
        or knowledge_service.get_dataset_label(session)
        or None,
        computed_at=run.computed_at,
        findings=findings,
        coverage=CoverageRead(
            ingredients_without_dose_limit=coverage.get("ingredients_without_dose_limit", []),
            ingredients_without_interaction_rules=coverage.get(
                "ingredients_without_interaction_rules", []
            ),
        ),
        unchecked_allergies=coverage.get("unchecked_allergies", []),
    )


# ---------------------------------------------------------------------------
# Issue review (Requirement 16)
# ---------------------------------------------------------------------------


def mark_reviewed(
    session: Session, profile_id: int, fingerprint: str, note: str | None
) -> None:
    """Store Reviewed state, the review date, and an optional note for a current finding."""
    _profile_or_404(session, profile_id)
    run = latest_run(session, profile_id)
    finding = next((f for f in (run.findings if run else []) if f["id"] == fingerprint), None)
    if finding is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that issue.", 404)
    existing = _reviews(session, profile_id).get(fingerprint)
    text = note.strip() if note and note.strip() else None
    if existing is None:
        session.add(
            IssueReview(
                profile_id=profile_id,
                kind="safety",
                fingerprint=fingerprint,
                inputs_hash=finding["inputs_hash"],
                note=text,
                reviewed_at=utcnow(),
            )
        )
    else:
        existing.inputs_hash = finding["inputs_hash"]
        existing.note = text
        existing.reviewed_at = utcnow()
    session.commit()


def reopen(session: Session, profile_id: int, fingerprint: str) -> None:
    _profile_or_404(session, profile_id)
    review = _reviews(session, profile_id).get(fingerprint)
    if review is None:
        raise AppError(ErrorCode.NOT_FOUND, "That issue is not marked as reviewed.", 404)
    session.delete(review)
    session.commit()


__all__ = [
    "get_analysis",
    "latest_run",
    "mark_reviewed",
    "medicine_facts",
    "patient_facts",
    "recompute_for_profile",
    "reopen",
    "run_analysis",
]
