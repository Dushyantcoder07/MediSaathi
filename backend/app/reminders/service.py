"""Reminder service: sync Missed status, extend events, record status changes, due list,
and history (Requirements 22, 23).

All event times are local wall-clock times in APP_TIMEZONE; ``acted_at`` and log times are UTC.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError, ErrorCode
from app.models import (
    ConfirmedMedicine,
    DailySchedule,
    DoseEntry,
    DoseEvent,
    DoseEventLog,
    PatientProfile,
)
from app.models.common import utcnow
from app.reminders import core
from app.reminders.events import create_events
from app.schemas.doses import (
    DoseDayGroup,
    DoseEventRead,
    DoseHistoryResponse,
)

_MESSAGES = {
    "status_not_allowed": "Missed is set automatically. Choose Taken or Skipped.",
    "undo_not_allowed": "A missed dose cannot be set back to pending. You can mark it taken or skipped.",
    "undo_window_passed": "This dose can no longer be set back to pending.",
    "too_early": "This dose is not due yet. You can mark it closer to its time.",
}


def _profile_or_404(session: Session, profile_id: int) -> PatientProfile:
    profile = session.get(PatientProfile, profile_id)
    if profile is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    return profile


def sync(session: Session, profile_id: int, now: datetime, grace_minutes: int) -> int:
    """Set Pending events past their Grace_Window to Missed (idempotent; never touches Taken
    or Skipped), log each change, and extend events of the schedule in effect."""
    profile = _profile_or_404(session, profile_id)
    overdue = list(
        session.execute(
            select(DoseEvent).where(
                DoseEvent.profile_id == profile_id, DoseEvent.status == core.PENDING
            )
        ).scalars()
    )
    changed = 0
    for event in overdue:
        if core.is_missed(event.status, event.scheduled_time, now, grace_minutes):
            event.status = core.MISSED
            session.add(DoseEventLog(event_id=event.id, old_status=core.PENDING,
                                     new_status=core.MISSED, changed_at=utcnow()))
            changed += 1
    # Rolling extension on app open (Requirement 22.1): keep today plus 6 days filled.
    for schedule in session.execute(
        select(DailySchedule).where(
            DailySchedule.profile_id == profile_id,
            DailySchedule.status.in_(("accepted", "outdated")),
        )
    ).scalars():
        create_events(session, schedule, profile.wake_time, now)
    session.commit()
    return changed


def set_status(
    session: Session, event_id: int, new: str, now: datetime, grace_minutes: int
) -> DoseEvent:
    event = session.get(DoseEvent, event_id)
    if event is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that dose.", 404)
    # A Pending event that is already overdue is treated as Missed first, so the rules
    # for a missed dose apply even if sync has not run yet.
    if core.is_missed(event.status, event.scheduled_time, now, grace_minutes):
        event.status = core.MISSED
        session.add(DoseEventLog(event_id=event.id, old_status=core.PENDING,
                                 new_status=core.MISSED, changed_at=utcnow()))
    decision = core.can_set(event.status, new, event.scheduled_time, now, grace_minutes)
    if not decision.allowed:
        session.commit()
        raise AppError(decision.reason or ErrorCode.VALIDATION_ERROR,
                       _MESSAGES.get(decision.reason or "", "This change is not allowed."), 409)
    if event.status != new:
        session.add(DoseEventLog(event_id=event.id, old_status=event.status,
                                 new_status=new, changed_at=utcnow()))
        event.status = new
        event.acted_at = None if new == core.PENDING else utcnow()
    session.commit()
    session.refresh(event)
    return event


def to_read(events: list[DoseEvent], session: Session) -> list[DoseEventRead]:
    if not events:
        return []
    medicines = {
        m.id: m for m in session.execute(
            select(ConfirmedMedicine).where(
                ConfirmedMedicine.id.in_({e.medicine_id for e in events})
            )
        ).scalars()
    }
    entries = {
        e.id: e for e in session.execute(
            select(DoseEntry).where(DoseEntry.id.in_({e.entry_id for e in events}))
        ).scalars()
    }
    result = []
    for event in events:
        medicine = medicines.get(event.medicine_id)
        entry = entries.get(event.entry_id)
        result.append(DoseEventRead(
            id=event.id,
            entry_id=event.entry_id,
            medicine_id=event.medicine_id,
            medicine_name=medicine.display_name if medicine else None,
            dose_text=entry.dose_text if entry else None,
            meal_relation=medicine.meal_relation if medicine else None,
            local_date=event.local_date,
            scheduled_time=event.scheduled_time,
            status=event.status,
            acted_at=event.acted_at,
            missed_guidance_key=core.MISSED_GUIDANCE_KEY if event.status == core.MISSED else None,
        ))
    return result


def due(session: Session, profile_id: int, now: datetime, grace_minutes: int) -> list[DoseEvent]:
    _profile_or_404(session, profile_id)
    rows = session.execute(
        select(DoseEvent)
        .where(DoseEvent.profile_id == profile_id, DoseEvent.status == core.PENDING,
               DoseEvent.scheduled_time <= now)
        .order_by(DoseEvent.scheduled_time, DoseEvent.id)
    ).scalars()
    return [e for e in rows if core.is_due(e.status, e.scheduled_time, now, grace_minutes)]


def history(
    session: Session,
    profile_id: int,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    medicine_id: int | None = None,
    status: str | None = None,
) -> DoseHistoryResponse:
    """Events grouped by schedule day, newest day first, with per-day counts. Events of
    inactive medicines are kept (Requirement 23.5)."""
    _profile_or_404(session, profile_id)
    query = select(DoseEvent).where(DoseEvent.profile_id == profile_id)
    if date_from is not None:
        query = query.where(DoseEvent.local_date >= date_from)
    if date_to is not None:
        query = query.where(DoseEvent.local_date <= date_to)
    if medicine_id is not None:
        query = query.where(DoseEvent.medicine_id == medicine_id)
    if status is not None:
        query = query.where(DoseEvent.status == status)
    events = list(session.execute(
        query.order_by(DoseEvent.local_date.desc(), DoseEvent.scheduled_time, DoseEvent.id)
    ).scalars())
    groups: dict[date, DoseDayGroup] = {}
    for read in to_read(events, session):
        group = groups.setdefault(read.local_date, DoseDayGroup(day=read.local_date))
        group.events.append(read)
        setattr(group.counts, read.status.value, getattr(group.counts, read.status.value) + 1)
    return DoseHistoryResponse(days=list(groups.values()))
