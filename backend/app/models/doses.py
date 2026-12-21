"""Dose events (one planned dose on one date) and their status change log."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class DoseEvent(Base):
    __tablename__ = "dose_event"
    __table_args__ = (UniqueConstraint("entry_id", "local_date", name="uq_dose_event_entry_date"),)
    # Events are also deleted by the database when their medicine or profile is deleted. The ORM
    # does not know those paths, so it must not warn when a row it wants to delete is already gone.
    __mapper_args__ = {"confirm_deleted_rows": False}

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("patient_profile.id", ondelete="CASCADE"), index=True
    )
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("dose_entry.id", ondelete="CASCADE"), index=True
    )
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("confirmed_medicine.id", ondelete="CASCADE"), index=True
    )
    # The schedule day. Local wall-clock datetime: a dose after midnight keeps the schedule day
    # in local_date, while scheduled_time carries the real calendar date and time.
    local_date: Mapped[date] = mapped_column(Date, index=True)
    scheduled_time: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|taken|skipped|missed
    acted_at: Mapped[datetime | None] = mapped_column(DateTime)  # UTC
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    logs: Mapped[list["DoseEventLog"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class DoseEventLog(Base):
    __tablename__ = "dose_event_log"
    __mapper_args__ = {"confirm_deleted_rows": False}  # see DoseEvent

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("dose_event.id", ondelete="CASCADE"), index=True
    )
    old_status: Mapped[str] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)  # UTC
