"""Dashboard aggregates (Requirements 5.9, 24)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError, ErrorCode
from app.models import (
    ConfirmedMedicine,
    DoseEvent,
    PatientProfile,
    Prescription,
    PrescriptionItem,
)
from app.reminders import service as reminder_service
from app.safety import service as safety_service
from app.scheduling import service as schedule_service
from app.schemas.dashboard import DashboardRead, DayStatusCounts, IndicatorCounts


def _indicator_counts(findings, finding_type: str) -> IndicatorCounts:
    counts = IndicatorCounts()
    for finding in findings:
        if finding.type.value == finding_type:
            name = finding.indicator.value
            setattr(counts, name, getattr(counts, name) + 1)
    return counts


def build_dashboard(
    session: Session, profile_id: int, now: datetime, grace_minutes: int
) -> DashboardRead:
    if session.get(PatientProfile, profile_id) is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    # Bring statuses up to date first, so today's list shows Missed doses correctly.
    reminder_service.sync(session, profile_id, now, grace_minutes)

    active = session.scalar(
        select(func.count()).select_from(ConfirmedMedicine).where(
            ConfirmedMedicine.profile_id == profile_id, ConfirmedMedicine.active.is_(True)
        )
    ) or 0
    any_confirmed = session.scalar(
        select(func.count()).select_from(ConfirmedMedicine).where(
            ConfirmedMedicine.profile_id == profile_id
        )
    ) or 0
    prescriptions = session.scalar(
        select(func.count()).select_from(Prescription).where(Prescription.profile_id == profile_id)
    ) or 0
    awaiting_review = session.scalar(
        select(func.count())
        .select_from(PrescriptionItem)
        .join(Prescription, PrescriptionItem.prescription_id == Prescription.id)
        .where(Prescription.profile_id == profile_id, PrescriptionItem.state == "pending")
    ) or 0

    analysis = safety_service.get_analysis(session, profile_id)
    checked = analysis.status == "checked" and any_confirmed > 0
    open_findings = sum(1 for f in analysis.findings if f.state == "open")

    schedule = schedule_service.current_schedule(session, profile_id)
    open_conflicts = 0
    if schedule is not None:
        open_conflicts = sum(
            1 for c in schedule_service.to_read(session, schedule).conflicts if c.state == "open"
        )

    today = now.date()
    today_events = list(session.execute(
        select(DoseEvent)
        .where(DoseEvent.profile_id == profile_id, DoseEvent.local_date == today)
        .order_by(DoseEvent.scheduled_time, DoseEvent.id)
    ).scalars())
    upcoming = list(session.execute(
        select(DoseEvent)
        .where(DoseEvent.profile_id == profile_id, DoseEvent.status == "pending",
               DoseEvent.scheduled_time > now)
        .order_by(DoseEvent.scheduled_time, DoseEvent.id)
        .limit(3)
    ).scalars())

    first_day = today - timedelta(days=6)
    week: dict = {first_day + timedelta(days=i): DayStatusCounts(day=first_day + timedelta(days=i))
                  for i in range(7)}
    rows = session.execute(
        select(DoseEvent.local_date, DoseEvent.status, func.count())
        .where(DoseEvent.profile_id == profile_id, DoseEvent.local_date >= first_day,
               DoseEvent.local_date <= today,
               DoseEvent.status.in_(("taken", "skipped", "missed")))
        .group_by(DoseEvent.local_date, DoseEvent.status)
    )
    for day, status, count in rows:
        if day in week:
            setattr(week[day], status, count)

    return DashboardRead(
        safety_status="checked" if checked else "not_checked",
        dataset_label=analysis.dataset_label,
        active_medicine_count=active,
        prescription_count=prescriptions,
        duplicate_counts=_indicator_counts(analysis.findings, "duplicate_ingredient"),
        interaction_counts=_indicator_counts(analysis.findings, "interaction"),
        open_issue_count=(open_findings if checked else 0) + open_conflicts + awaiting_review,
        today_events=reminder_service.to_read(today_events, session),
        upcoming_events=reminder_service.to_read(upcoming, session),
        last_7_days=[week[d] for d in sorted(week)],
    )
