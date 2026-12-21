"""Shared schema pieces: the error body, the time-of-day type, and language names.

``ErrorResponse`` describes the JSON that ``app/errors.py`` returns:
{"error": {"code": "...", "message": "...", "fields": [{"field": "...", "message": "..."}],
"error_id": null}}
"""

from datetime import time
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

# Language codes: English, Hindi, Marwari. The interface itself is only English or Hindi.
Language = Literal["en", "hi", "mwr"]
InterfaceLanguage = Literal["en", "hi"]


def _time_to_text(value):
    """Accept a ``datetime.time`` (from the database) and turn it into "HH:MM"."""
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return value


# A 24-hour clock time such as "07:30". The format is checked here; order rules between times
# (for example meal order) belong to the profile validation service.
TimeStr = Annotated[
    str,
    BeforeValidator(_time_to_text),
    StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$"),
]


class ErrorField(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[ErrorField] = Field(default_factory=list)
    error_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
