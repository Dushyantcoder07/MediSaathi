"""Patient profile schemas.

Times are "HH:MM" text; only the format is checked here. The age range, required-field messages,
and the order of meal times are checked by the profile validation service (task 6.1).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import InterfaceLanguage, Language, TimeStr


class ProfileBase(BaseModel):
    name: str
    age: int
    weight_kg: float | None = Field(default=None, gt=0)
    preferred_language: Language
    interface_language: InterfaceLanguage = "en"
    instruction_language: Language = "en"
    allergies: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    wake_time: TimeStr
    sleep_time: TimeStr
    breakfast_time: TimeStr
    lunch_time: TimeStr
    dinner_time: TimeStr


class ProfileCreate(ProfileBase):
    pass


class ProfileUpdate(ProfileBase):
    """PUT replaces the whole profile, so it has the same fields as a new profile."""


class ProfileRead(ProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_demo: bool = False
    ai_consent_at: datetime | None = None
    web_consent_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConsentRequest(BaseModel):
    """Records that the User acknowledged the AI notice or the web lookup notice."""

    kind: Literal["ai", "web"]
