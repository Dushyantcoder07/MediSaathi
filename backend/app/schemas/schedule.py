"""Daily schedule schemas. Clock times are "HH:MM" text in the patient's local time."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.scheduling.types import Basis, ConflictType, Slot
from app.schemas.common import TimeStr

ScheduleStatus = Literal["proposed", "accepted", "outdated", "superseded"]


class DoseEntryRead(BaseModel):
    """One planned intake. The medicine fields are filled by the service for display."""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    medicine_id: int
    medicine_name: str | None = None
    strength: str | None = None
    meal_relation: str | None = None
    clock_time: TimeStr
    slot: Slot
    basis: Basis
    assumed: bool = False
    dose_text: str | None = None
    # Display text in the requested language, filled by the Vernacular Assistant.
    slot_label: str | None = None
    meal_relation_label: str | None = None


class ConflictRead(BaseModel):
    """A Schedule_Conflict. It never changes a dose time."""

    id: str
    inputs_hash: str = ""
    type: ConflictType
    medicine_ids: list[int] = Field(default_factory=list)
    message_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    source: str | None = None
    state: Literal["open", "reviewed"] = "open"
    reviewed_at: datetime | None = None
    review_note: str | None = None
    title: str | None = None
    verification_notice: str | None = None


class UnscheduledRead(BaseModel):
    """An active medicine without a definite frequency."""

    medicine_id: int
    medicine_name: str | None = None
    reason_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    reason_text: str | None = None


class AssumptionRead(BaseModel):
    message_key: str
    medicine_id: int | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    text: str | None = None


class ScheduleRead(BaseModel):
    id: int
    status: ScheduleStatus
    created_at: datetime
    accepted_at: datetime | None = None
    entries: list[DoseEntryRead] = Field(default_factory=list)
    conflicts: list[ConflictRead] = Field(default_factory=list)
    unscheduled: list[UnscheduledRead] = Field(default_factory=list)
    as_needed: list[int] = Field(default_factory=list)  # medicine IDs: "only when needed"
    assumptions: list[AssumptionRead] = Field(default_factory=list)
    banner: str | None = None  # "proposal, not yet verified" text while status is proposed
