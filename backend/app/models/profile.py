"""Patient profile: the root of all patient data."""

from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, Numeric, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class PatientProfile(Base):
    __tablename__ = "patient_profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    age: Mapped[int]
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    interface_language: Mapped[str] = mapped_column(String(10), default="en")
    instruction_language: Mapped[str] = mapped_column(String(10), default="en")
    allergies: Mapped[list] = mapped_column(JSON, default=list)
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    wake_time: Mapped[time] = mapped_column(Time)
    sleep_time: Mapped[time] = mapped_column(Time)
    breakfast_time: Mapped[time] = mapped_column(Time)
    lunch_time: Mapped[time] = mapped_column(Time)
    dinner_time: Mapped[time] = mapped_column(Time)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_consent_at: Mapped[datetime | None] = mapped_column(DateTime)
    web_consent_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # Deleting a profile removes everything below it (Requirement 27.10). The database does the
    # work through ON DELETE CASCADE; the ORM cascade covers rows that are already loaded.
    prescriptions: Mapped[list["Prescription"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    medicines: Mapped[list["ConfirmedMedicine"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    safety_runs: Mapped[list["SafetyRun"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    issue_reviews: Mapped[list["IssueReview"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    schedules: Mapped[list["DailySchedule"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
