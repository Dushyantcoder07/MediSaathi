"""Prescription, upload result, and prescription item schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue

PrescriptionStatus = Literal[
    "uploaded", "reading_text", "extracting", "needs_review", "needs_manual_entry", "failed"
]
UploadRejectReason = Literal[
    "unsupported_type", "too_large", "too_many_pages", "too_many_files", "unreadable"
]


def _check_field_names(names):
    unknown = [n for n in names if n not in ITEM_FIELD_NAMES]
    if unknown:
        raise ValueError("unknown item field name")
    return names


class OcrPage(BaseModel):
    text: str
    confidence: float | None = None
    source: Literal["text_layer", "ocr"] = "ocr"


class PrescriptionRead(BaseModel):
    """The stored file path is never returned."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    source_type: Literal["file", "manual"]
    original_filename: str | None = None
    page_count: int | None = None
    status: PrescriptionStatus
    status_detail: str | None = None
    ocr_pages: list[OcrPage] = Field(default_factory=list)
    created_at: datetime


class UploadFileResult(BaseModel):
    """Outcome for one submitted file. A rejected file never blocks the others."""

    filename: str
    status: Literal["accepted", "rejected"]
    reason: UploadRejectReason | None = None
    message: str | None = None  # plain-language reason for a rejected file
    prescription_id: int | None = None


class UploadResponse(BaseModel):
    results: list[UploadFileResult]


class ItemCreate(BaseModel):
    """A medicine entered by hand. Keys of ``fields`` are item field names."""

    fields: dict[str, str | None] = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def _known_fields(cls, value):
        _check_field_names(value)
        return value


class ManualPrescriptionCreate(BaseModel):
    items: list[ItemCreate] = Field(default_factory=list)


class ItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    prescription_id: int
    fields: dict[str, FieldValue] = Field(default_factory=dict)
    # Strength and ingredient exactly as written on the prescription.
    rx_stated: dict[str, str | None] = Field(default_factory=dict)
    state: Literal["pending", "accepted", "rejected"] = "pending"


class ItemPatch(BaseModel):
    """Edit or confirm fields of an item.

    ``edits`` maps a field name to its new value (the field becomes user-verified).
    ``confirm`` lists fields that the User accepts as they are.
    """

    edits: dict[str, str | None] = Field(default_factory=dict)
    confirm: list[str] = Field(default_factory=list)

    @field_validator("edits", "confirm")
    @classmethod
    def _known_fields(cls, value):
        _check_field_names(value)
        return value
