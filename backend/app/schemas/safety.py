"""Safety finding, analysis response, and issue review schemas.

The enums come from the pure safety core so the API and the engine cannot drift apart.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.safety.types import FindingType, Indicator, Severity


class ExplanationRead(BaseModel):
    en: str = ""
    hi: str | None = None  # None when no curated Hindi text exists


class FindingRead(BaseModel):
    """One Safety_Finding as shown to the User, with its review state."""

    id: str
    inputs_hash: str
    type: FindingType
    severity: Severity
    verification_required: bool = False
    indicator: Indicator
    medicine_ids: list[int] = Field(default_factory=list)
    ingredient: str | None = None
    message_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    explanation: ExplanationRead = Field(default_factory=ExplanationRead)
    source: str = ""
    dataset_label: str = ""
    details: dict[str, Any] = Field(default_factory=dict)
    state: Literal["open", "reviewed"] = "open"
    reviewed_at: datetime | None = None
    review_note: str | None = None
    # Display text in the requested language, filled by the Vernacular Assistant.
    title: str | None = None
    label: str | None = None
    verification_notice: str | None = None
    explanation_text: str | None = None
    explanation_notice: str | None = None


class CoverageRead(BaseModel):
    ingredients_without_dose_limit: list[str] = Field(default_factory=list)
    ingredients_without_interaction_rules: list[str] = Field(default_factory=list)


class SafetyAnalysisResponse(BaseModel):
    status: Literal["checked", "not_checked"]
    dataset_label: str | None = None
    computed_at: datetime | None = None
    findings: list[FindingRead] = Field(default_factory=list)
    coverage: CoverageRead = Field(default_factory=CoverageRead)
    unchecked_allergies: list[str] = Field(default_factory=list)


class ReviewRequest(BaseModel):
    """Mark a finding or schedule conflict as reviewed with a doctor or pharmacist."""

    kind: Literal["safety", "schedule"]
    fingerprint: str
    note: str | None = None
