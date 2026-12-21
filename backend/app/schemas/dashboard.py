"""Dashboard schema."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.doses import DoseEventRead


class IndicatorCounts(BaseModel):
    information: int = 0
    caution: int = 0
    high_priority: int = 0
    verification_required: int = 0


class DayStatusCounts(BaseModel):
    day: date
    taken: int = 0
    skipped: int = 0
    missed: int = 0


class DashboardRead(BaseModel):
    # "not_checked": the UI shows "not yet checked" instead of zero issue counts.
    safety_status: Literal["checked", "not_checked"]
    dataset_label: str | None = None
    active_medicine_count: int = 0
    prescription_count: int = 0
    duplicate_counts: IndicatorCounts = Field(default_factory=IndicatorCounts)
    interaction_counts: IndicatorCounts = Field(default_factory=IndicatorCounts)
    # Open findings + open conflicts + items awaiting review.
    open_issue_count: int = 0
    today_events: list[DoseEventRead] = Field(default_factory=list)
    upcoming_events: list[DoseEventRead] = Field(default_factory=list, max_length=3)
    last_7_days: list[DayStatusCounts] = Field(default_factory=list)
