"""Time model and slot mapping (Requirements 19.2, 19.4, 21.1, 21.4).

All math uses minutes relative to the wake-up time: ``rel(t) = (t - wake) mod 1440``. The
waking length is ``L = (sleep - wake) mod 1440``, so a sleep time after midnight needs no
special case (design D8). Pure functions.
"""

from __future__ import annotations

from app.scheduling.config import SchedulerConfig
from app.scheduling.types import RoutineTimes, Slot

DAY = 1440
_SLOT_ORDER = tuple(Slot)


def rel(clock: int, routine: RoutineTimes) -> int:
    return (clock - routine.wake) % DAY


def waking_length(routine: RoutineTimes) -> int:
    return (routine.sleep - routine.wake) % DAY


def to_clock(relative: int, routine: RoutineTimes) -> int:
    return (routine.wake + relative) % DAY


def inside_waking(relative: int, routine: RoutineTimes) -> bool:
    return 0 <= relative <= waking_length(routine)


def format_clock(clock: int) -> str:
    clock %= DAY
    return f"{clock // 60:02d}:{clock % 60:02d}"


def slot_boundaries(routine: RoutineTimes, config: SchedulerConfig) -> tuple[int, ...]:
    """Start of each slot in relative minutes, clipped so they never decrease."""
    b = rel(routine.breakfast, routine)
    d = rel(routine.dinner, routine)
    length = waking_length(routine)
    raw = (
        0,
        b - config.before_food_offset,
        b,
        b + config.after_meal_window,
        d - config.before_food_offset,
        d,
        d + config.after_meal_window,
    )
    bounds: list[int] = []
    previous = 0
    for value in raw:
        value = min(max(value, previous), length)
        bounds.append(value)
        previous = value
    return tuple(bounds)


def slot_for_time(relative: int, routine: RoutineTimes, config: SchedulerConfig) -> Slot:
    """Slot of a dose that has only a clock time. Total and non-decreasing in ``relative``."""
    bounds = slot_boundaries(routine, config)
    slot = _SLOT_ORDER[0]
    for index, start in enumerate(bounds):
        if relative >= start:
            slot = _SLOT_ORDER[index]
    return slot


def slot_for_meal(anchor: str, relation: str) -> Slot:
    """Slot of a meal-anchored dose, from the meal and the relation (Requirement 21.4)."""
    if anchor == "bedtime" or relation == "At_Bedtime":
        return Slot.BEDTIME
    before = relation in ("Before_Food", "Empty_Stomach")
    if anchor == "breakfast":
        return Slot.BEFORE_BREAKFAST if before else Slot.AFTER_BREAKFAST
    if anchor == "lunch":
        return Slot.AFTERNOON
    return Slot.BEFORE_DINNER if before else Slot.AFTER_DINNER
