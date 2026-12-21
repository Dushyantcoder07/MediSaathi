"""Scheduler core: ``propose(routine, medicines, rules, config) -> ScheduleResult``.

A pure function (no database, network, or LLM). It places doses with the documented rules,
reports conflicts without moving any time (Requirement 20.7), and lists every default it
applied as an assumption (Requirement 19.9).

``RegimenFacts.frequency`` is an ``app.regimen.FrequencySpec``, ``quantity`` an
``app.regimen.Quantity`` (or None), and ``meal_relation`` a ``MealRelation`` value such as
``"After_Food"``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Sequence

from app.frozen import to_pairs
from app.knowledge.types import SeparationRule
from app.regimen.types import FrequencyKind, FrequencySpec, Quantity
from app.scheduling.config import (
    DEFAULT_CONFIG,
    FREQUENCY_ANCHORS,
    PATTERN_ANCHORS,
    SchedulerConfig,
)
from app.scheduling.conflicts import (
    Placed,
    incompatible_relation_conflicts,
    make_conflict,
    separation_conflicts,
)
from app.scheduling.timemodel import (
    format_clock,
    inside_waking,
    rel,
    slot_for_meal,
    slot_for_time,
    to_clock,
    waking_length,
)
from app.scheduling.types import (
    Assumption,
    Basis,
    ConflictType,
    DoseEntry,
    RegimenFacts,
    RoutineTimes,
    ScheduleConflict,
    ScheduleResult,
    UnscheduledItem,
)

_KNOWN_RELATIONS = {
    "Before_Food", "After_Food", "With_Food", "Empty_Stomach", "At_Bedtime",
    "No_Food_Restriction",
}


@dataclass(frozen=True)
class _Candidate:
    relative: int  # may be outside the waking period
    anchor: str | None  # meal anchor, or None for a clock-time dose
    basis: Basis
    assumed: bool
    dose_text: str | None
    requirement: str  # what produced the time, for conflict text
    relation: str = "Unspecified"  # the meal relation used for this dose


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _dose_text(quantity: Quantity | None, amount: Decimal | None = None) -> str | None:
    value = amount if amount is not None else (quantity.value if quantity else None)
    if value is None:
        return None
    unit = quantity.unit if quantity and quantity.unit else ""
    return f"{_fmt(value)} {unit}".strip()


def _anchor_relative(anchor: str, relation: str, routine: RoutineTimes, config: SchedulerConfig) -> int:
    """Relative minute for a meal-anchored dose. Not clipped: it may fall outside waking."""
    if anchor == "bedtime" or relation == "At_Bedtime":
        return waking_length(routine) - config.bedtime_offset
    meal = rel({"breakfast": routine.breakfast, "lunch": routine.lunch,
                "dinner": routine.dinner}[anchor], routine)
    if relation == "Before_Food":
        return meal - config.before_food_offset
    if relation == "After_Food":
        return meal + config.after_food_offset
    if relation == "Empty_Stomach":
        return meal - config.empty_stomach_offset
    return meal  # With_Food, No_Food_Restriction, Unspecified


def _meal_candidates(
    anchors: Sequence[str],
    amounts: Sequence[Decimal | None],
    medicine: RegimenFacts,
    routine: RoutineTimes,
    config: SchedulerConfig,
    basis: Basis,
    assumed: bool,
) -> list[_Candidate]:
    relation = medicine.meal_relation
    candidates = []
    for position, anchor in enumerate(anchors):
        # "At bedtime" applies to the last dose of the day; earlier doses keep the meal anchor.
        use_relation = relation
        if relation == "At_Bedtime" and position < len(anchors) - 1:
            use_relation = "Unspecified"
        unspecified = use_relation not in _KNOWN_RELATIONS and anchor != "bedtime"
        candidates.append(
            _Candidate(
                relative=_anchor_relative(anchor, use_relation, routine, config),
                anchor="bedtime" if use_relation == "At_Bedtime" else anchor,
                basis=basis,
                assumed=assumed or unspecified,
                dose_text=_dose_text(medicine.quantity, amounts[position]),
                requirement=f"{use_relation}:{anchor}",
                relation=use_relation,
            )
        )
    return candidates


def _plan(
    medicine: RegimenFacts, routine: RoutineTimes, config: SchedulerConfig
) -> tuple[list[_Candidate], list[Assumption], UnscheduledItem | None, bool]:
    """Candidates for one medicine, its assumptions, an unscheduled item, and as-needed flag."""
    spec: FrequencySpec = medicine.frequency
    kind = spec.kind
    mid = medicine.medicine_id
    assumptions: list[Assumption] = []
    if medicine.meal_relation not in _KNOWN_RELATIONS and kind in (
        FrequencyKind.PATTERN, FrequencyKind.TIMES_PER_DAY
    ):
        assumptions.append(Assumption("assumption.meal_unspecified", mid))

    if kind is FrequencyKind.AS_NEEDED:
        return [], [], None, True
    if kind is FrequencyKind.PATTERN:
        anchors, amounts = [], []
        for position, amount in enumerate(spec.pattern[: len(PATTERN_ANCHORS)]):
            if amount > 0:
                anchors.append(PATTERN_ANCHORS[position])
                amounts.append(amount)
        if not anchors:
            return [], [], UnscheduledItem(mid, "unscheduled.empty_pattern"), False
        return (
            _meal_candidates(anchors, amounts, medicine, routine, config, Basis.MEAL_RULE, False),
            assumptions, None, False,
        )
    if kind is FrequencyKind.TIMES_PER_DAY:
        anchors = FREQUENCY_ANCHORS.get(spec.doses_per_day or 0)
        if anchors is None:
            return [], [], UnscheduledItem(
                mid, "unscheduled.frequency_not_mappable",
                to_pairs({"doses_per_day": spec.doses_per_day}),
            ), False
        assumptions.append(
            Assumption("assumption.frequency_mapping", mid,
                       to_pairs({"doses_per_day": spec.doses_per_day, "anchors": tuple(anchors)}))
        )
        return (
            _meal_candidates(anchors, [None] * len(anchors), medicine, routine, config,
                             Basis.ASSUMED_MAPPING, True),
            assumptions, None, False,
        )
    if kind is FrequencyKind.FIXED_TIMES:
        candidates = []
        for text in spec.fixed_times:
            clock = int(text[:2]) * 60 + int(text[3:5])
            candidates.append(
                _Candidate(rel(clock, routine), None, Basis.EXPLICIT_TIME, False,
                           _dose_text(medicine.quantity), f"explicit:{text}",
                           medicine.meal_relation)
            )
        return candidates, assumptions, None, False
    if kind is FrequencyKind.INTERVAL:
        hours = spec.interval_hours or 0
        if hours <= 0 or 24 % hours != 0:
            return [], [], UnscheduledItem(
                mid, "unscheduled.interval_uneven", to_pairs({"interval_hours": hours})
            ), False
        assumptions.append(Assumption("assumption.interval_first_dose", mid,
                                      to_pairs({"interval_hours": hours})))
        candidates = [
            _Candidate(k * hours * 60, None, Basis.INTERVAL, k == 0,
                       _dose_text(medicine.quantity), f"interval:{hours}",
                       medicine.meal_relation)
            for k in range(24 // hours)
        ]
        return candidates, assumptions, None, False
    return [], [], UnscheduledItem(mid, "unscheduled.unknown_frequency"), False


def propose(
    routine: RoutineTimes,
    medicines: Sequence[RegimenFacts],
    rules: Iterable[SeparationRule] = (),
    config: SchedulerConfig = DEFAULT_CONFIG,
) -> ScheduleResult:
    meds = sorted(medicines, key=lambda m: m.medicine_id)
    by_id = {m.medicine_id: m for m in meds}
    entries: list[tuple[int, DoseEntry]] = []
    placed: list[Placed] = []
    conflicts: list[ScheduleConflict] = []
    unscheduled: list[UnscheduledItem] = []
    as_needed: list[int] = []
    assumptions: list[Assumption] = []

    for medicine in meds:
        candidates, notes, skipped, needed = _plan(medicine, routine, config)
        assumptions += notes
        if needed:
            as_needed.append(medicine.medicine_id)
            continue
        if skipped is not None:
            unscheduled.append(skipped)
            continue
        outside: list[_Candidate] = []
        for candidate in candidates:
            if not inside_waking(candidate.relative, routine):
                outside.append(candidate)  # never moved to fit (Requirements 19.6, 20.7)
                continue
            clock = to_clock(candidate.relative, routine)
            slot = (
                slot_for_meal(candidate.anchor, candidate.relation)
                if candidate.anchor
                else slot_for_time(candidate.relative, routine, config)
            )
            entries.append((
                candidate.relative,
                DoseEntry(
                    medicine_id=medicine.medicine_id,
                    clock_time=clock,
                    slot=slot,
                    basis=candidate.basis,
                    assumed=candidate.assumed,
                    dose_text=candidate.dose_text,
                    meal_relation=medicine.meal_relation,
                ),
            ))
            placed.append(Placed(medicine.medicine_id, candidate.relative, clock,
                                 candidate.relation))
        if outside:
            times = tuple(format_clock(to_clock(c.relative, routine)) for c in outside)
            requirement = outside[0].requirement
            if outside[0].basis is Basis.INTERVAL:
                conflicts.append(make_conflict(
                    ConflictType.INTERVAL_DOES_NOT_FIT, (medicine,), routine,
                    {"medicine": medicine.display_name, "times": times,
                     "required_doses": len(candidates), "fitting_doses": len(candidates) - len(outside),
                     "interval_hours": medicine.frequency.interval_hours},
                ))
            else:
                conflicts.append(make_conflict(
                    ConflictType.OUTSIDE_WAKING_PERIOD, (medicine,), routine,
                    {"medicine": medicine.display_name, "times": times,
                     "requirement": requirement},
                    discriminator=",".join(c.requirement for c in outside),
                ))

    conflicts += incompatible_relation_conflicts(placed, by_id, routine, config)
    conflicts += separation_conflicts(placed, by_id, rules, routine)
    entries.sort(key=lambda pair: (pair[0], pair[1].medicine_id))
    return ScheduleResult(
        entries=tuple(entry for _relative, entry in entries),
        conflicts=tuple(sorted(conflicts, key=lambda c: (c.type.value, c.medicine_ids, c.id))),
        unscheduled=tuple(unscheduled),
        as_needed=tuple(as_needed),
        assumptions=tuple(assumptions),
    )
