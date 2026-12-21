"""Dose event, status change, and history schemas."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DoseStatus(StrEnum):
    PENDING = "pending"
    TAKEN = "taken"
    SKIPPED = "skipped"
    MISSED = "missed"


class DoseEventRead(BaseModel):
    """One dose on one date. The medicine fields are filled by the service for display."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    entry_id: int
    medicine_id: int
    medicine_name: str | None = None
    dose_text: str | None = None
    meal_relation: str | None = None
    local_date: date
    scheduled_time: datetime
    status: DoseStatus
    acted_at: datetime | None = None
    # Set on Missed events: key of the "do not take a double dose, ask your doctor" text.
    missed_guidance_key: str | None = None


class DoseStatusRequest(BaseModel):
    """The User can set Taken or Skipped, or undo to Pending. Missed is set only by sync."""

    status: Literal["taken", "skipped", "pending"]


class DoseSyncResponse(BaseModel):
    missed_count: int  # events that this sync changed to Missed


class DoseCounts(BaseModel):
    taken: int = 0
    skipped: int = 0
    missed: int = 0
    pending: int = 0


class DoseDayGroup(BaseModel):
    day: date
    counts: DoseCounts = Field(default_factory=DoseCounts)
    events: list[DoseEventRead] = Field(default_factory=list)


class DoseHistoryResponse(BaseModel):
    """Days with the newest day first."""

    days: list[DoseDayGroup] = Field(default_factory=list)
