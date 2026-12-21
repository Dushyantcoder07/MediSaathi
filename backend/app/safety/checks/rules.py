"""Knowledge-base rule checks: interactions, dose limits, monitoring, allergies, conditions.

Severity, explanation, and source always come from the matching rule (Requirements 11.2,
11.3). Nothing here recommends stopping or changing a medicine (Requirement 10.6).
"""

from __future__ import annotations

from decimal import Decimal
from itertools import combinations

from app.knowledge.types import DoseLimitRule, KnowledgeSnapshot
from app.safety.checks.common import (
    RECOMMENDATION_KEY,
    Draft,
    ingredient_index,
    medicine_refs,
    normalize_term,
    ref_key,
    severity_of,
    terms_match,
)
from app.safety.checks.exposure import (
    Exposure,
    exposures_by_key,
    format_mg,
    medicine_exposure,
    to_mg,
    total_exposure,
)
from app.safety.types import (
    Explanation,
    FindingType,
    MedicineFacts,
    PatientFacts,
    Severity,
)

# ---------------------------------------------------------------------------
# Interactions (Requirement 11)
# ---------------------------------------------------------------------------


def check_interactions(
    medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> list[Draft]:
    """One finding per rule and pair of different medicines whose ingredients match it."""
    index = ingredient_index(kb)
    refs = {medicine.id: medicine_refs(medicine, index) for medicine in medicines}
    drafts: list[Draft] = []
    for first, second in combinations(medicines, 2):
        r1, r2 = refs[first.id], refs[second.id]
        for rule in sorted(kb.interaction_rules, key=lambda r: r.id):
            a, b = ref_key(rule.a), ref_key(rule.b)
            if a in r1 and b in r2:
                labels = (r1[a], r2[b])
            elif b in r1 and a in r2:
                labels = (r1[b], r2[a])
            else:
                continue
            drafts.append(
                Draft(
                    type=FindingType.INTERACTION,
                    severity=severity_of(rule.severity),
                    verification_required=False,
                    medicine_ids=(first.id, second.id),
                    ingredient=" + ".join(labels),
                    rule_id=rule.id,
                    message_key="finding.interaction.title",
                    params={
                        "medicines": (first.display_name, second.display_name),
                        "ingredients": labels,
                        "recommendation_key": RECOMMENDATION_KEY,
                    },
                    explanation=Explanation(rule.explanation_en, rule.explanation_hi),
                    source=rule.source,
                    details={"source_severity_label": rule.source_severity_label},
                )
            )
    return drafts


# ---------------------------------------------------------------------------
# Dose limits (Requirements 10.5, 12.3, 12.4)
# ---------------------------------------------------------------------------


def _band(rule: DoseLimitRule) -> str:
    low = "" if rule.age_min is None else str(rule.age_min)
    high = "" if rule.age_max is None else str(rule.age_max)
    return f"{low}-{high}"


def _applies(rule: DoseLimitRule, age: int) -> bool:
    return (rule.age_min is None or age >= rule.age_min) and (
        rule.age_max is None or age <= rule.age_max
    )


def _limit_params(rule: DoseLimitRule, limit_mg: Decimal) -> dict:
    return {
        "limit_mg": format_mg(limit_mg),
        "limit_amount": format_mg(rule.max_daily_amount),
        "limit_unit": rule.unit,
        "age_band": _band(rule),
    }


def check_dose_limits(
    patient: PatientFacts,
    medicines: tuple[MedicineFacts, ...],
    kb: KnowledgeSnapshot,
    duplicates: dict[str, Draft],
) -> list[Draft]:
    """Dose-limit and check-not-performed drafts. Raises matching duplicate drafts to High."""
    index = ingredient_index(kb)
    exposures = exposures_by_key(medicines)
    by_ingredient: dict[str, list[DoseLimitRule]] = {}
    for rule in kb.dose_limits:
        by_ingredient.setdefault(rule.ingredient_id, []).append(rule)

    drafts: list[Draft] = []
    present = sorted(
        {fact.canonical_id for m in medicines for fact in m.ingredients if fact.canonical_id}
    )
    for ingredient_id in present:
        rules = by_ingredient.get(ingredient_id)
        if not rules:
            continue  # reported in the coverage summary
        name = index[ingredient_id].canonical_name if ingredient_id in index else ingredient_id
        holders = tuple(
            m.id for m in medicines if any(f.canonical_id == ingredient_id for f in m.ingredients)
        )
        applicable = [r for r in rules if _applies(r, patient.age)]
        if not applicable:
            drafts.append(
                Draft(
                    type=FindingType.CHECK_NOT_PERFORMED,
                    severity=Severity.INFORMATION,
                    verification_required=False,
                    medicine_ids=holders,
                    ingredient=name,
                    rule_id="dose_limit_age",
                    message_key="finding.check_not_performed.dose_limit_age",
                    params={"ingredient": name, "age": patient.age},
                    source=", ".join(sorted({r.source for r in rules})),
                )
            )
            continue
        # The lowest applicable limit is used, so overlapping bands never hide an excess.
        candidates = [(to_mg(r.max_daily_amount, r.unit), r.id, r) for r in applicable]
        usable = sorted((mg, rid, r) for mg, rid, r in candidates if mg is not None)
        if not usable:
            continue  # the limit unit is not a mass unit; nothing can be compared exactly
        limit_mg, _rid, rule = usable[0]

        # A single medicine above the limit (Requirement 12.3).
        for medicine in medicines:
            for fact in medicine.ingredients:
                if fact.canonical_id != ingredient_id:
                    continue
                exposure = medicine_exposure(medicine, fact)
                if exposure.amount_mg is not None and exposure.amount_mg > limit_mg:
                    drafts.append(
                        Draft(
                            type=FindingType.DOSE_LIMIT,
                            severity=Severity.HIGH,
                            verification_required=False,
                            medicine_ids=(medicine.id,),
                            ingredient=name,
                            rule_id=rule.id,
                            message_key="finding.dose_limit.title",
                            params={
                                "ingredient": name,
                                "medicine": medicine.display_name,
                                "daily_mg": format_mg(exposure.amount_mg),
                                "recommendation_key": RECOMMENDATION_KEY,
                                **_limit_params(rule, limit_mg),
                            },
                            explanation=Explanation(rule.note or ""),
                            source=rule.source,
                        )
                    )

        # Several medicines together above the limit (Requirement 10.5).
        duplicate = duplicates.get(ingredient_id)
        if duplicate is None:
            continue
        group: list[Exposure] = [
            e for e in exposures[ingredient_id] if e.medicine_id in duplicate.medicine_ids
        ]
        total, _reasons = total_exposure(group)
        if total is not None and total > limit_mg:
            duplicate.severity = Severity.HIGH
            duplicate.source = rule.source
            duplicate.params.update(_limit_params(rule, limit_mg))
            duplicate.params["recommendation_key"] = RECOMMENDATION_KEY
            duplicate.details["limit_rule_id"] = rule.id
            duplicate.details["limit_exceeded"] = True
    return drafts


# ---------------------------------------------------------------------------
# Monitoring (Requirement 13)
# ---------------------------------------------------------------------------


def check_monitoring(
    medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> list[Draft]:
    index = ingredient_index(kb)
    rules_by_ingredient: dict[str, list] = {}
    for rule in sorted(kb.monitoring_rules, key=lambda r: r.id):
        rules_by_ingredient.setdefault(rule.ingredient_id, []).append(rule)

    drafts: list[Draft] = []
    for medicine in medicines:
        recorded = " ".join(
            text for text in (medicine.monitoring_note, medicine.special_instructions) if text
        ).casefold()
        seen: set[str] = set()
        for fact in medicine.ingredients:
            info = index.get(fact.canonical_id or "")
            if info is None or not info.narrow_window or info.id in seen:
                continue
            seen.add(info.id)
            rules = rules_by_ingredient.get(info.id, [])
            rule = rules[0] if rules else None
            keywords = rule.keywords if rule else ()
            if keywords:
                has_note = any(k.casefold() in recorded for k in keywords if k.strip())
            else:
                has_note = bool(recorded.strip())
            params: dict = {"ingredient": info.canonical_name, "medicine": medicine.display_name}
            if not has_note:
                params["label_key"] = "finding.monitoring.not_recorded"
            drafts.append(
                Draft(
                    type=FindingType.MONITORING,
                    severity=Severity.CAUTION,
                    verification_required=not has_note,
                    medicine_ids=(medicine.id,),
                    ingredient=info.canonical_name,
                    rule_id=rule.id if rule else info.id,
                    message_key="finding.monitoring.title",
                    params=params,
                    explanation=Explanation(
                        rule.guidance_en if rule else "", rule.guidance_hi if rule else None
                    ),
                    source=rule.source if rule else info.source,
                    details={"monitoring_recorded": has_note},
                )
            )
    return drafts


# ---------------------------------------------------------------------------
# Allergies (Requirements 14.1, 14.3)
# ---------------------------------------------------------------------------


def _medicine_terms(medicine: MedicineFacts, kb: KnowledgeSnapshot) -> list[str]:
    index = ingredient_index(kb)
    terms = [medicine.brand_norm, medicine.display_name]
    for fact in medicine.ingredients:
        terms.append(fact.name_norm)
        info = index.get(fact.canonical_id or "")
        if info is not None:
            terms.extend((info.canonical_name, *info.synonyms, *info.classes))
    return [t for t in terms if t]


def _kb_terms(kb: KnowledgeSnapshot) -> list[str]:
    terms: list[str] = []
    for info in kb.ingredients:
        terms.extend((info.canonical_name, *info.synonyms, *info.classes))
    return terms


def check_allergies(
    patient: PatientFacts, medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> tuple[list[Draft], tuple[str, ...]]:
    """Allergy drafts and the allergy entries that matched no knowledge base term."""
    drafts: list[Draft] = []
    matched: set[str] = set()
    kb_terms = _kb_terms(kb)
    for allergy in sorted(set(patient.allergies_norm)):
        if not normalize_term(allergy):
            continue
        for medicine in medicines:
            hit = next(
                (term for term in _medicine_terms(medicine, kb) if terms_match(allergy, term)),
                None,
            )
            if hit is None:
                continue
            matched.add(allergy)
            drafts.append(
                Draft(
                    type=FindingType.ALLERGY,
                    severity=Severity.HIGH,
                    verification_required=False,
                    medicine_ids=(medicine.id,),
                    ingredient=hit,
                    rule_id="allergy:" + normalize_term(allergy),
                    message_key="finding.allergy.title",
                    params={
                        "allergy": allergy,
                        "medicine": medicine.display_name,
                        "matched_term": hit,
                        "recommendation_key": RECOMMENDATION_KEY,
                    },
                    source="Patient profile allergy list",
                )
            )
    unchecked = tuple(
        allergy
        for allergy in sorted(set(patient.allergies_norm))
        if normalize_term(allergy)
        and allergy not in matched
        and not any(terms_match(allergy, term) for term in kb_terms)
    )
    return drafts, unchecked


# ---------------------------------------------------------------------------
# Condition cautions (Requirement 14.2)
# ---------------------------------------------------------------------------


def check_conditions(
    patient: PatientFacts, medicines: tuple[MedicineFacts, ...], kb: KnowledgeSnapshot
) -> list[Draft]:
    index = ingredient_index(kb)
    drafts: list[Draft] = []
    conditions = [c for c in sorted(set(patient.conditions_norm)) if normalize_term(c)]
    if not conditions:
        return drafts
    for medicine in medicines:
        refs = medicine_refs(medicine, index)
        for rule in sorted(kb.condition_rules, key=lambda r: r.id):
            key = ref_key(rule.a)
            if key not in refs:
                continue
            condition = next(
                (
                    c
                    for c in conditions
                    for term in rule.condition_terms
                    if terms_match(term, c) or terms_match(c, term)
                ),
                None,
            )
            if condition is None:
                continue
            drafts.append(
                Draft(
                    type=FindingType.CONDITION_CAUTION,
                    severity=severity_of(rule.severity),
                    verification_required=False,
                    medicine_ids=(medicine.id,),
                    ingredient=refs[key],
                    rule_id=rule.id,
                    message_key="finding.condition_caution.title",
                    params={
                        "condition": condition,
                        "medicine": medicine.display_name,
                        "ingredient": refs[key],
                        "recommendation_key": RECOMMENDATION_KEY,
                    },
                    explanation=Explanation(rule.explanation_en, rule.explanation_hi),
                    source=rule.source,
                )
            )
    return drafts
