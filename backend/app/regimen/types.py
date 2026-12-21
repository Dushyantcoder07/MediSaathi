"""Result types for the regimen parsers.

All types are frozen and hashable. The parsers never raise: text they do not
recognise comes back as one of the ``UNKNOWN_*`` values (or
``MealRelation.UNSPECIFIED``), so callers can always tell "not understood"
apart from a real value.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Iterable


class FrequencyKind(str, Enum):
    PATTERN = "pattern"
    TIMES_PER_DAY = "times_per_day"
    FIXED_TIMES = "fixed_times"
    INTERVAL = "interval"
    AS_NEEDED = "as_needed"
    UNKNOWN = "unknown"


class MealRelation(str, Enum):
    BEFORE_FOOD = "Before_Food"
    AFTER_FOOD = "After_Food"
    WITH_FOOD = "With_Food"
    EMPTY_STOMACH = "Empty_Stomach"
    AT_BEDTIME = "At_Bedtime"
    NO_FOOD_RESTRICTION = "No_Food_Restriction"
    UNSPECIFIED = "Unspecified"


@dataclass(frozen=True)
class FrequencySpec:
    """How often a medicine is taken.

    Which fields are filled depends on ``kind``:

    * ``PATTERN``: ``pattern`` holds the quantity for morning, afternoon, night
      and an optional bedtime slot, for example ``(1, 0, 1)``.
    * ``TIMES_PER_DAY``: ``doses_per_day`` holds the count.
    * ``FIXED_TIMES``: ``fixed_times`` holds sorted, unique ``"HH:MM"`` strings.
    * ``INTERVAL``: ``interval_hours`` holds N for "every N hours".
    * ``AS_NEEDED`` and ``UNKNOWN``: no other field is set.

    ``doses_per_day`` is also filled for the other counted kinds, and is
    ``None`` when it cannot be a whole number (for example every 5 hours).
    Build specs with the ``make_*`` functions so the fields stay consistent.
    """

    kind: FrequencyKind
    pattern: tuple[Decimal, ...] = ()
    fixed_times: tuple[str, ...] = ()
    interval_hours: int | None = None
    doses_per_day: int | None = None

    @property
    def is_known(self) -> bool:
        return self.kind is not FrequencyKind.UNKNOWN


UNKNOWN_FREQUENCY = FrequencySpec(FrequencyKind.UNKNOWN)
AS_NEEDED = FrequencySpec(FrequencyKind.AS_NEEDED)


def make_pattern(entries: Iterable[Decimal | int | str]) -> FrequencySpec:
    values = tuple(Decimal(e) for e in entries)
    return FrequencySpec(
        FrequencyKind.PATTERN,
        pattern=values,
        doses_per_day=sum(1 for v in values if v > 0),
    )


def make_times_per_day(count: int) -> FrequencySpec:
    return FrequencySpec(FrequencyKind.TIMES_PER_DAY, doses_per_day=count)


def make_fixed_times(times: Iterable[str]) -> FrequencySpec:
    ordered = tuple(sorted(set(times)))
    return FrequencySpec(
        FrequencyKind.FIXED_TIMES, fixed_times=ordered, doses_per_day=len(ordered)
    )


def make_interval(hours: int) -> FrequencySpec:
    per_day = 24 // hours if hours > 0 and 24 % hours == 0 else None
    return FrequencySpec(
        FrequencyKind.INTERVAL, interval_hours=hours, doses_per_day=per_day
    )


@dataclass(frozen=True)
class Quantity:
    """Units taken per dose, for example 2 tablets or 5 ml.

    ``unit`` is a canonical name (``tablet``, ``capsule``, ``ml``, ``drop``,
    ``puff``, ``teaspoon``, ``tablespoon``, ``sachet``, ``unit``, ``mg``,
    ``mcg``, ``g``, ``injection``, ``patch``) or ``None`` when the text gave a
    bare number. ``value`` is ``None`` for an unknown quantity.
    """

    value: Decimal | None = None
    unit: str | None = None

    @property
    def is_known(self) -> bool:
        return self.value is not None


UNKNOWN_QUANTITY = Quantity()


@dataclass(frozen=True)
class Duration:
    """How long the course lasts: a number of days, or ongoing."""

    days: int | None = None
    ongoing: bool = False

    @property
    def is_known(self) -> bool:
        return self.ongoing or self.days is not None


UNKNOWN_DURATION = Duration()
