"""Prescriptions, their items, pack scans, and enrichment suggestions."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class Prescription(Base):
    __tablename__ = "prescription"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("patient_profile.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(20), default="file")  # file | manual
    original_filename: Mapped[str | None] = mapped_column(String(255))
    stored_path: Mapped[str | None] = mapped_column(String(500))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    page_count: Mapped[int | None] = mapped_column(Integer)
    # uploaded | reading_text | extracting | needs_review | needs_manual_entry | failed
    status: Mapped[str] = mapped_column(String(30), default="uploaded")
    status_detail: Mapped[str | None] = mapped_column(Text)
    # List of {"text": ..., "confidence": ... | null, "source": "text_layer" | "ocr"} per page.
    ocr_pages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    items: Mapped[list["PrescriptionItem"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class PrescriptionItem(Base):
    __tablename__ = "prescription_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    prescription_id: Mapped[int] = mapped_column(
        ForeignKey("prescription.id", ondelete="CASCADE"), index=True
    )
    # Map of field name to FieldValue (value, provenance, original_value, uncertain, ...).
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    # Strength and ingredient exactly as written on the prescription.
    rx_stated: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(20), default="pending")  # pending | accepted | rejected

    pack_scans: Mapped[list["PackScan"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    suggestions: Mapped[list["EnrichmentSuggestion"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class PackScan(Base):
    __tablename__ = "pack_scan"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("prescription_item.id", ondelete="CASCADE"), index=True
    )
    stored_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="uploaded")
    ocr_text: Mapped[str | None] = mapped_column(Text)
    extracted: Mapped[dict | None] = mapped_column(JSON)  # Product_Details with snippets
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EnrichmentSuggestion(Base):
    __tablename__ = "enrichment_suggestion"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("prescription_item.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(10))  # kb | web
    payload: Mapped[dict] = mapped_column(JSON, default=dict)  # Product_Details
    source_url: Mapped[str | None] = mapped_column(String(1000))
    source_snippet: Mapped[str | None] = mapped_column(Text)
    source_tier: Mapped[str | None] = mapped_column(String(30))  # official | pharmacy_listing
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime)
    match_score: Mapped[float | None] = mapped_column(Float)
    state: Mapped[str] = mapped_column(String(20), default="suggested")
    # All source URLs when equal suggestions from several pages are merged.
    sources: Mapped[list] = mapped_column(JSON, default=list)
