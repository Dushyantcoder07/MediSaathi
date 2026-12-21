"""Daily schedules and their planned doses."""

from datetime import datetime, time

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class DailySchedule(Base):
    __tablename__ = "daily_schedule"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("patient_profile.id", ondelete="CASCADE"), index=True
    )
    # proposed | accepted | outdated | superseded
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    # conflicts, unscheduled, as_needed, assumptions
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime)

    entries: Mapped[list["DoseEntry"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class DoseEntry(Base):
    __tablename__ = "dose_entry"
    # A dose entry is also deleted by the database when its medicine is deleted. The ORM does not
    # know that path, so it must not warn when a row it wants to delete is already gone.
    __mapper_args__ = {"confirm_deleted_rows": False}

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("daily_schedule.id", ondelete="CASCADE"), index=True
    )
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("confirmed_medicine.id", ondelete="CASCADE"), index=True
    )
    clock_time: Mapped[time] = mapped_column(Time)  # local wall-clock time
    slot: Mapped[str] = mapped_column(String(30))
    # explicit_time | meal_rule | interval | assumed_mapping
    basis: Mapped[str] = mapped_column(String(30))
    assumed: Mapped[bool] = mapped_column(Boolean, default=False)
    dose_text: Mapped[str | None] = mapped_column(String(100))

    events: Mapped[list["DoseEvent"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
