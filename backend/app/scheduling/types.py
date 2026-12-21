"""Immutable input and output types of the Scheduler core.

All clock times are whole minutes since midnight (0 to 1439), which keeps the schedule
math (minutes relative to the wake-up time) free of date and time-zone handling.
Every class is a frozen data class with hashable fields. No database or network access.
"""

from collections.abc import Hashable
from dataclasses import dataclass
from enum import StrEnum

from app.frozen import Pairs

# Placeholders for the regimen parser types. Replace these aliases with the frozen
# ``FrequencySpec`` and ``Quantity`` from ``app.regimen`` and a ``MealRelation`` enum
# when the regimen package provides them. The values must be hashable.
FrequencySpecLike = Hashable
QuantityLike = Hashable
MealRelationLike = str


class Slot(StrEnum):
    """Schedule_Slot, declared in timeline order."""

    EARLY_MORNING = "early_morning"
    BEFORE_BREAKFAST = "before_breakfast"
    AFTER_BREAKFAST = "after_breakfast"
    AFTERNOON = "afternoon"
    BEFORE_DINNER = "before_dinner"
    AFTER_DINNER = "after_dinner"
    BEDTIME = "bedtime"


class Basis(StrEnum):
    """Why a Dose_Entry has its time."""

    EXPLICIT_TIME = "explicit_time"
    MEAL_RULE = "meal_rule"
    INTERVAL = "interval"
    ASSUMED_MAPPING = "assumed_mapping"


class ConflictType(StrEnum):
    OUTSIDE_WAKING_PERIOD = "outside_waking_period"
    INCOMPATIBLE_MEAL_RELATIONS = "incompatible_meal_relations"
    SEPARATION_RULE = "separation_rule"
    INTERVAL_DOES_NOT_FIT = "interval_does_not_fit"


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RoutineTimes:
    """Patient routine as minutes since midnight. Sleep may be earlier than wake (after midnight)."""

    wake: int
    sleep: int
    breakfast: int
    lunch: int
    dinner: int


@dataclass(frozen=True)
class RegimenFacts:
    """One active medicine as the Scheduler sees it."""

    medicine_id: int
    display_name: str
    frequency: FrequencySpecLike
    quantity: QuantityLike | None
    meal_relation: MealRelationLike
    ingredients_canonical: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DoseEntry:
    """One planned intake: one clock time, one slot, and the basis of that time."""

    medicine_id: int
    clock_time: int
    slot: Slot
    basis: Basis
    assumed: bool
    dose_text: str | None = None
    meal_relation: MealRelationLike = "unspecified"


@dataclass(frozen=True)
class ScheduleConflict:
    """A timing problem shown to the User. Never changes any dose time."""

    id: str
    inputs_hash: str
    type: ConflictType
    medicine_ids: tuple[int, ...]
    message_key: str
    params: Pairs = ()
    source: str | None = None


@dataclass(frozen=True)
class UnscheduledItem:
    """An active medicine that has no definite frequency, with the reason."""

    medicine_id: int
    reason_key: str
    params: Pairs = ()


@dataclass(frozen=True)
class Assumption:
    """A default the Scheduler applied, shown to the User as an assumption."""

    message_key: str
    medicine_id: int | None = None
    params: Pairs = ()


@dataclass(frozen=True)
class ScheduleResult:
    entries: tuple[DoseEntry, ...] = ()
    conflicts: tuple[ScheduleConflict, ...] = ()
    unscheduled: tuple[UnscheduledItem, ...] = ()
    as_needed: tuple[int, ...] = ()
    assumptions: tuple[Assumption, ...] = ()
