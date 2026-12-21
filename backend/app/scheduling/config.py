"""Documented Scheduler defaults (design section 14, copied into docs/scheduler-rules.md).

All values are minutes. They are shown to the User as assumptions where they apply.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SchedulerConfig:
    before_food_offset: int = 30  # minutes before the meal
    after_food_offset: int = 30  # minutes after the meal
    empty_stomach_offset: int = 60  # minutes before the meal
    bedtime_offset: int = 30  # minutes before the sleep time
    same_time_tolerance: int = 15  # incompatible meal relations closer than this conflict
    after_meal_window: int = 120  # length of the After breakfast and After dinner slots


DEFAULT_CONFIG = SchedulerConfig()

# Count-only frequencies: which anchors the doses go to (each labelled assumed).
FREQUENCY_ANCHORS: dict[int, tuple[str, ...]] = {
    1: ("breakfast",),
    2: ("breakfast", "dinner"),
    3: ("breakfast", "lunch", "dinner"),
    4: ("breakfast", "lunch", "dinner", "bedtime"),
}

# A pattern entry position maps to an anchor: morning, afternoon, night, bedtime.
PATTERN_ANCHORS: tuple[str, ...] = ("breakfast", "lunch", "dinner", "bedtime")
