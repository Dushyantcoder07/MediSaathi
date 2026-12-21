"""Pure patient profile validation.

Time order uses minutes relative to wake-up (design D8), so a sleep time after midnight
works without a special case: ``rel(t) = (t - wake) mod 1440``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import time
from typing import Any, Mapping

_TIME_PATTERN = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
_LANGUAGES = {"en", "hi", "mwr"}

_TIME_LABELS = {
    "wake_time": "wake-up time",
    "sleep_time": "sleep time",
    "breakfast_time": "breakfast time",
    "lunch_time": "lunch time",
    "dinner_time": "dinner time",
}


@dataclass(frozen=True)
class FieldError:
    field: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "message": self.message}


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _minutes(value: Any) -> int | None:
    if isinstance(value, time):
        return value.hour * 60 + value.minute
    if isinstance(value, str) and _TIME_PATTERN.match(value):
        return int(value[:2]) * 60 + int(value[3:])
    return None


def validate_profile(data: Mapping[str, Any]) -> list[FieldError]:
    """Return one plain-language error per invalid or missing field.

    An empty list means the profile is valid. The function never raises. A Pydantic
    model may be passed as well as a plain mapping.
    """
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    errors: list[FieldError] = []

    if not _present(data.get("name")):
        errors.append(FieldError("name", "Please enter the patient's name."))

    age = data.get("age")
    if not _present(age):
        errors.append(FieldError("age", "Please enter the patient's age."))
    elif isinstance(age, bool) or not isinstance(age, int) or not 0 <= age <= 120:
        errors.append(FieldError("age", "Age must be a whole number from 0 to 120."))

    language = data.get("preferred_language")
    if not _present(language):
        errors.append(
            FieldError("preferred_language", "Please choose a preferred language.")
        )
    elif language not in _LANGUAGES:
        errors.append(
            FieldError(
                "preferred_language", "Choose English, Hindi, or Marwari as the language."
            )
        )

    weight = data.get("weight_kg")
    if _present(weight):
        try:
            valid_weight = float(weight) > 0
        except (TypeError, ValueError):
            valid_weight = False
        if not valid_weight:
            errors.append(FieldError("weight_kg", "Weight must be greater than zero."))

    minutes: dict[str, int] = {}
    for field_name, label in _TIME_LABELS.items():
        value = data.get(field_name)
        if not _present(value):
            errors.append(FieldError(field_name, f"Please enter the {label}."))
            continue
        parsed = _minutes(value)
        if parsed is None:
            errors.append(
                FieldError(field_name, f"Enter the {label} as a 24-hour time like 07:30.")
            )
            continue
        minutes[field_name] = parsed

    if len(minutes) == len(_TIME_LABELS):
        wake = minutes["wake_time"]
        relative = {name: (value - wake) % 1440 for name, value in minutes.items()}
        if not (
            0 < relative["breakfast_time"]
            < relative["lunch_time"]
            < relative["dinner_time"]
            < relative["sleep_time"]
        ):
            errors.append(
                FieldError(
                    "breakfast_time",
                    "Breakfast, lunch, and dinner must be in that order between "
                    "wake-up and sleep.",
                )
            )

    return errors