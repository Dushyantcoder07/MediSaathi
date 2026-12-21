"""Schedule conflict detection (Requirement 20).

Conflicts are reported, never resolved: no function here changes a dose time or a meal
relation (Requirement 20.7). Each conflict carries a plain-language message key.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Iterable

from app.frozen import to_pairs
from app.knowledge.types import SeparationRule
from app.scheduling.config import SchedulerConfig
from app.scheduling.timemodel import format_clock
from app.scheduling.types import ConflictType, RegimenFacts, RoutineTimes, ScheduleConflict

# Pairs of meal relations that cannot share one time (Requirement 20.3).
INCOMPATIBLE = {
    frozenset(("Empty_Stomach", "After_Food")),
    frozenset(("Empty_Stomach", "With_Food")),
    frozenset(("Before_Food", "After_Food")),
}


@dataclass(frozen=True)
class Placed:
    """A placed dose in relative minutes, as the conflict checks see it."""

    medicine_id: int
    relative: int
    clock: int
    meal_relation: str


def _digest(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _regimen_inputs(medicine: RegimenFacts) -> list:
    return [
        medicine.medicine_id,
        repr(medicine.frequency),
        repr(medicine.quantity),
        medicine.meal_relation,
        list(medicine.ingredients_canonical),
    ]


def make_conflict(
    type_: ConflictType,
    medicines: Iterable[RegimenFacts],
    routine: RoutineTimes,
    params: dict,
    discriminator: str = "",
    source: str | None = None,
) -> ScheduleConflict:
    meds = sorted(medicines, key=lambda m: m.medicine_id)
    ids = tuple(m.medicine_id for m in meds)
    frozen = to_pairs(
        {k: tuple(v) if isinstance(v, list) else v for k, v in params.items()}
    )
    return ScheduleConflict(
        id=_digest([type_.value, list(ids), discriminator]),
        # Routine times are part of the inputs: a changed routine re-opens a reviewed conflict.
        inputs_hash=_digest(
            [type_.value, [_regimen_inputs(m) for m in meds],
             [routine.wake, routine.sleep, routine.breakfast, routine.lunch, routine.dinner]]
        ),
        type=type_,
        medicine_ids=ids,
        message_key=f"conflict.{type_.value}",
        params=frozen,
        source=source,
    )


def incompatible_relation_conflicts(
    placed: list[Placed],
    by_id: dict[int, RegimenFacts],
    routine: RoutineTimes,
    config: SchedulerConfig,
) -> list[ScheduleConflict]:
    found: dict[str, ScheduleConflict] = {}
    for first, second in combinations(placed, 2):
        if first.medicine_id == second.medicine_id:
            continue
        if abs(first.relative - second.relative) >= config.same_time_tolerance:
            continue
        if frozenset((first.meal_relation, second.meal_relation)) not in INCOMPATIBLE:
            continue
        a, b = sorted((first, second), key=lambda p: p.medicine_id)
        conflict = make_conflict(
            ConflictType.INCOMPATIBLE_MEAL_RELATIONS,
            (by_id[a.medicine_id], by_id[b.medicine_id]),
            routine,
            {
                "medicines": (by_id[a.medicine_id].display_name, by_id[b.medicine_id].display_name),
                "relations": (a.meal_relation, b.meal_relation),
                "times": (format_clock(a.clock), format_clock(b.clock)),
            },
            discriminator=f"{a.relative}:{b.relative}",
        )
        found.setdefault(conflict.id, conflict)
    return list(found.values())


def separation_conflicts(
    placed: list[Placed],
    by_id: dict[int, RegimenFacts],
    rules: Iterable[SeparationRule],
    routine: RoutineTimes,
) -> list[ScheduleConflict]:
    """Two medicines whose ingredients need a gap, with doses closer than that gap."""
    conflicts: list[ScheduleConflict] = []
    for rule in sorted(rules, key=lambda r: r.id):
        holders_a = {m.medicine_id for m in by_id.values() if rule.a_ref in m.ingredients_canonical}
        holders_b = {m.medicine_id for m in by_id.values() if rule.b_ref in m.ingredients_canonical}
        pairs: dict[tuple[int, int], int] = {}
        for x in placed:
            for y in placed:
                if x.medicine_id == y.medicine_id:
                    continue
                if x.medicine_id in holders_a and y.medicine_id in holders_b:
                    gap = abs(x.relative - y.relative)
                    key = tuple(sorted((x.medicine_id, y.medicine_id)))
                    if gap < rule.min_gap_minutes and gap < pairs.get(key, 10**9):
                        pairs[key] = gap
        for (first, second), gap in sorted(pairs.items()):
            conflicts.append(
                make_conflict(
                    ConflictType.SEPARATION_RULE,
                    (by_id[first], by_id[second]),
                    routine,
                    {
                        "medicines": (by_id[first].display_name, by_id[second].display_name),
                        "min_gap_minutes": rule.min_gap_minutes,
                        "actual_gap_minutes": gap,
                        "rule_text": rule.explanation_en,
                    },
                    discriminator=rule.id,
                    source=rule.source,
                )
            )
    return conflicts
