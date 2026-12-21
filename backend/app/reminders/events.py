"""Dose event creation for an accepted schedule (Requirement 22.1).

One ``dose_event`` per entry per schedule day, unique on (entry_id, local_date). Times are
local wall-clock datetimes in ``APP_TIMEZONE``. Events for today are created only for times
after the acceptance moment. A dose after midnight belongs to the previous schedule day:
``local_date`` is the schedule day, ``scheduled_time`` the real date and time.

Task 17.1 extends this module with rolling extension, sync, and status changes.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import ConfirmedMedicine, DailySchedule, DoseEvent

DAYS_AHEAD = 7  # today and the next 6 days


def local_now(timezone: str) -> datetime:
    """Current local wall-clock time as a naive datetime."""
    return datetime.now(ZoneInfo(timezone)).replace(tzinfo=None)


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def scheduled_datetime(day: date, clock: time, wake: time) -> datetime:
    """Real date and time of a dose on schedule day ``day``; times before wake-up are the
    next calendar morning (the waking period crosses midnight)."""
    moment = datetime.combine(day, clock)
    if _minutes(clock) < _minutes(wake):
        moment += timedelta(days=1)
    return moment


def _within_duration(medicine: ConfirmedMedicine, day: date) -> bool:
    if medicine.duration_ongoing or not medicine.duration_days:
        return True
    start = medicine.start_date or day
    return start <= day < start + timedelta(days=medicine.duration_days)


def create_events(
    session: Session,
    schedule: DailySchedule,
    wake: time,
    now: datetime,
    days: int = DAYS_AHEAD,
) -> int:
    """Create missing events from ``now`` for ``days`` schedule days. Returns the count."""
    existing = {
        (entry_id, local_date)
        for entry_id, local_date in session.execute(
            select(DoseEvent.entry_id, DoseEvent.local_date).where(
                DoseEvent.entry_id.in_([e.id for e in schedule.entries] or [-1])
            )
        )
    }
    medicines = {
        m.id: m
        for m in session.execute(
            select(ConfirmedMedicine).where(
                ConfirmedMedicine.id.in_({e.medicine_id for e in schedule.entries} or {-1})
            )
        ).scalars()
    }
    # A dose after midnight on the previous schedule day may still be ahead of us.
    first_day = now.date() - timedelta(days=1)
    created = 0
    for entry in schedule.entries:
        medicine = medicines.get(entry.medicine_id)
        if medicine is None or not medicine.active:
            continue
        for offset in range(days + 1):
            day = first_day + timedelta(days=offset)
            if day > now.date() + timedelta(days=days - 1):
                break
            moment = scheduled_datetime(day, entry.clock_time, wake)
            if moment <= now or (entry.id, day) in existing or not _within_duration(medicine, day):
                continue
            session.add(
                DoseEvent(
                    profile_id=schedule.profile_id,
                    entry_id=entry.id,
                    medicine_id=entry.medicine_id,
                    local_date=day,
                    scheduled_time=moment,
                    status="pending",
                )
            )
            existing.add((entry.id, day))
            created += 1
    session.flush()
    return created


def cancel_future_events(session: Session, schedule: DailySchedule, now: datetime) -> None:
    """Remove future Pending events of a schedule; past and acted events are kept."""
    entry_ids = [e.id for e in schedule.entries]
    if not entry_ids:
        return
    session.execute(
        delete(DoseEvent).where(
            DoseEvent.entry_id.in_(entry_ids),
            DoseEvent.status == "pending",
            DoseEvent.scheduled_time > now,
        )
    )
