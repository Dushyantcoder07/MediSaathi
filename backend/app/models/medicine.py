"""Confirmed medicines and their active ingredients."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class ConfirmedMedicine(Base):
    __tablename__ = "confirmed_medicine"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("patient_profile.id", ondelete="CASCADE"), index=True
    )
    # Deleting a prescription or item must not silently remove a confirmed medicine and its
    # dose history, so these two links are cleared instead of cascading.
    prescription_id: Mapped[int | None] = mapped_column(
        ForeignKey("prescription.id", ondelete="SET NULL"), index=True
    )
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("prescription_item.id", ondelete="SET NULL"), index=True
    )
    display_name: Mapped[str] = mapped_column(String(200))
    brand_name: Mapped[str | None] = mapped_column(String(200))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    dosage_form: Mapped[str | None] = mapped_column(String(100))
    # Matches kb_medicine.id (integer). No foreign key: the link must survive a knowledge
    # base reload, and the resolver clears or re-links it.
    kb_medicine_id: Mapped[int | None] = mapped_column(Integer)
    match_type: Mapped[str | None] = mapped_column(String(20))  # exact | candidates | unidentified
    rx_strength_text: Mapped[str | None] = mapped_column(String(100))
    rx_ingredient_text: Mapped[str | None] = mapped_column(String(200))
    dose_text: Mapped[str | None] = mapped_column(String(100))
    units_per_dose: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    dose_unit: Mapped[str | None] = mapped_column(String(30))
    frequency_kind: Mapped[str | None] = mapped_column(String(20))
    frequency_text: Mapped[str | None] = mapped_column(String(200))
    pattern: Mapped[list | None] = mapped_column(JSON)
    fixed_times: Mapped[list | None] = mapped_column(JSON)
    interval_hours: Mapped[int | None] = mapped_column(Integer)
    doses_per_day: Mapped[int | None] = mapped_column(Integer)
    meal_relation: Mapped[str | None] = mapped_column(String(30))
    duration_days: Mapped[int | None] = mapped_column(Integer)
    duration_ongoing: Mapped[bool] = mapped_column(Boolean, default=False)
    special_instructions: Mapped[str | None] = mapped_column(Text)
    monitoring_note: Mapped[str | None] = mapped_column(Text)
    doctor_name: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    start_date: Mapped[date | None] = mapped_column(Date)
    parse_status: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    ingredients: Mapped[list["MedicineIngredient"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class MedicineIngredient(Base):
    __tablename__ = "medicine_ingredient"

    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("confirmed_medicine.id", ondelete="CASCADE"), index=True
    )
    name_raw: Mapped[str] = mapped_column(String(200))
    # Matches kb_ingredient.id, a string such as "ING-0001". No foreign key, for the same
    # reason as kb_medicine_id above. Empty for an unmapped ingredient.
    canonical_ingredient_id: Mapped[str | None] = mapped_column(String(50))
    strength_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    strength_unit: Mapped[str | None] = mapped_column(String(20))  # mcg | mg | g | IU | other
    strength_basis: Mapped[str | None] = mapped_column(String(20))  # per_unit | per_ml
    provenance: Mapped[str | None] = mapped_column(String(30))
    source_url: Mapped[str | None] = mapped_column(String(1000))
