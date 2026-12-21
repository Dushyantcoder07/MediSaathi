"""Regimen parsers: turn prescription text into structured, comparable values.

Pure standard-library code. Every ``parse_*`` function accepts any input,
never raises, and returns an "unknown" result for text it does not recognise.
"""

from .duration import parse_duration
from .frequency import daily_units, format_frequency, parse_frequency
from .meal import parse_meal_relation
from .quantity import parse_dose_quantity
from .types import (
    AS_NEEDED,
    UNKNOWN_DURATION,
    UNKNOWN_FREQUENCY,
    UNKNOWN_QUANTITY,
    Duration,
    FrequencyKind,
    FrequencySpec,
    MealRelation,
    Quantity,
    make_fixed_times,
    make_interval,
    make_pattern,
    make_times_per_day,
)

__all__ = [
    "AS_NEEDED",
    "UNKNOWN_DURATION",
    "UNKNOWN_FREQUENCY",
    "UNKNOWN_QUANTITY",
    "Duration",
    "FrequencyKind",
    "FrequencySpec",
    "MealRelation",
    "Quantity",
    "daily_units",
    "format_frequency",
    "make_fixed_times",
    "make_interval",
    "make_pattern",
    "make_times_per_day",
    "parse_dose_quantity",
    "parse_duration",
    "parse_frequency",
    "parse_meal_relation",
]
