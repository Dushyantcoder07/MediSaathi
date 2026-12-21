"""Scheduler service: build regimen facts, store proposals, accept, and conflict reviews
(Requirements 1.8, 16, 19.1, 19.10, 19.11, 20.6).
"""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError, ErrorCode
from app.knowledge import service as knowledge_service
from app.models import (
    ConfirmedMedicine,
    DailySchedule,
    DoseEntry,
    IssueReview,
    PatientProfile,
)
from app.models.common import utcnow
from app.regimen import (
    AS_NEEDED,
    UNKNOWN_FREQUENCY,
    make_fixed_times,
    make_interval,
    make_pattern,
    make_times_per_day,
)
from app.regimen.types import FrequencySpec, Quantity
from app.reminders.events import cancel_future_events, create_events
from app.resolver import service as resolver_service
from app.resolver.core import canonicalize_ingredient
from app.scheduling.core import propose
from app.scheduling.types import RegimenFacts, RoutineTimes, ScheduleResult
from app.schemas.schedule import (
    AssumptionRead,
    ConflictRead,
    DoseEntryRead,
    ScheduleRead,
    UnscheduledRead,
)

IN_EFFECT = ("accepted", "outdated")


# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def routine_times(profile: PatientProfile) -> RoutineTimes:
    return RoutineTimes(
        wake=_minutes(profile.wake_time),
        sleep=_minutes(profile.sleep_time),
        breakfast=_minutes(profile.breakfast_time),
        lunch=_minutes(profile.lunch_time),
        dinner=_minutes(profile.dinner_time),
    )


def frequency_spec(medicine: ConfirmedMedicine) -> FrequencySpec:
    kind = medicine.frequency_kind
    try:
        if kind == "pattern" and medicine.pattern:
            return make_pattern(Decimal(str(v)) for v in medicine.pattern)
        if kind == "times_per_day" and medicine.doses_per_day:
            return make_times_per_day(int(medicine.doses_per_day))
        if kind == "fixed_times" and medicine.fixed_times:
            return make_fixed_times(medicine.fixed_times)
        if kind == "interval" and medicine.interval_hours:
            return make_interval(int(medicine.interval_hours))
        if kind == "as_needed":
            return AS_NEEDED
    except (ArithmeticError, TypeError, ValueError):
        pass
    return UNKNOWN_FREQUENCY


def regimen_facts(medicine: ConfirmedMedicine, index) -> RegimenFacts:
    ids = {row.canonical_ingredient_id for row in medicine.ingredients if row.canonical_ingredient_id}
    if not ids and medicine.rx_ingredient_text:
        for part in medicine.rx_ingredient_text.replace("+", ",").split(","):
            mapped = canonicalize_ingredient(part.strip(), index)
            if mapped.ingredient_id:
                ids.add(mapped.ingredient_id)
    quantity = None
    if medicine.units_per_dose is not None:
        quantity = Quantity(Decimal(str(medicine.units_per_dose)), medicine.dose_unit)
    return RegimenFacts(
        medicine_id=medicine.id,
        display_name=medicine.display_name,
        frequency=frequency_spec(medicine),
        quantity=quantity,
        meal_relation=medicine.meal_relation or "Unspecified",
        ingredients_canonical=tuple(sorted(ids)),
    )


def _profile_or_404(session: Session, profile_id: int) -> PatientProfile:
    profile = session.get(PatientProfile, profile_id)
    if profile is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    return profile


def compute(session: Session, profile_id: int) -> ScheduleResult:
    """Run the pure core over the active medicines (Requirement 5.8). Reads only."""
    profile = _profile_or_404(session, profile_id)
    medicines = session.execute(
        select(ConfirmedMedicine)
        .options(selectinload(ConfirmedMedicine.ingredients))
        .where(ConfirmedMedicine.profile_id == profile_id, ConfirmedMedicine.active.is_(True))
        .order_by(ConfirmedMedicine.id)
    ).scalars()
    index = resolver_service.build_knowledge_index(session)
    facts = [regimen_facts(m, index) for m in medicines]
    rules = knowledge_service.build_snapshot(session).separation_rules
    return propose(routine_times(profile), facts, rules)


# ---------------------------------------------------------------------------
# Serialising
# ---------------------------------------------------------------------------


def _thaw(value: Any) -> Any:
    if isinstance(value, tuple) and value and all(
        isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) for v in value
    ):
        return {k: _thaw(v) for k, v in value}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def _result_json(result: ScheduleResult) -> dict:
    return {
        "conflicts": [
            {
                "id": c.id,
                "inputs_hash": c.inputs_hash,
                "type": c.type.value,
                "medicine_ids": list(c.medicine_ids),
                "message_key": c.message_key,
                "params": _thaw(c.params) if c.params else {},
                "source": c.source,
            }
            for c in result.conflicts
        ],
        "unscheduled": [
            {"medicine_id": u.medicine_id, "reason_key": u.reason_key,
             "params": _thaw(u.params) if u.params else {}}
            for u in result.unscheduled
        ],
        "as_needed": list(result.as_needed),
        "assumptions": [
            {"message_key": a.message_key, "medicine_id": a.medicine_id,
             "params": _thaw(a.params) if a.params else {}}
            for a in result.assumptions
        ],
    }


def _reviews(session: Session, profile_id: int) -> dict[str, IssueReview]:
    rows = session.execute(
        select(IssueReview).where(
            IssueReview.profile_id == profile_id, IssueReview.kind == "schedule"
        )
    ).scalars()
    return {row.fingerprint: row for row in rows}


def to_read(session: Session, schedule: DailySchedule) -> ScheduleRead:
    medicines = {
        m.id: m
        for m in session.execute(
            select(ConfirmedMedicine).where(ConfirmedMedicine.profile_id == schedule.profile_id)
        ).scalars()
    }
    reviews = _reviews(session, schedule.profile_id)
    result = schedule.result or {}
    entries = sorted(schedule.entries, key=lambda e: (e.id,))
    conflicts = []
    for data in result.get("conflicts", []):
        review = reviews.get(data["id"])
        reviewed = review is not None and review.inputs_hash == data["inputs_hash"]
        conflicts.append(ConflictRead(
            **data,
            state="reviewed" if reviewed else "open",
            reviewed_at=review.reviewed_at if reviewed else None,
            review_note=review.note if reviewed else None,
        ))
    return ScheduleRead(
        id=schedule.id,
        status=schedule.status,
        created_at=schedule.created_at,
        accepted_at=schedule.accepted_at,
        entries=[
            DoseEntryRead(
                id=e.id,
                medicine_id=e.medicine_id,
                medicine_name=medicines[e.medicine_id].display_name if e.medicine_id in medicines else None,
                strength=medicines[e.medicine_id].rx_strength_text if e.medicine_id in medicines else None,
                meal_relation=medicines[e.medicine_id].meal_relation if e.medicine_id in medicines else None,
                clock_time=e.clock_time,
                slot=e.slot,
                basis=e.basis,
                assumed=e.assumed,
                dose_text=e.dose_text,
            )
            for e in entries
        ],
        conflicts=conflicts,
        unscheduled=[
            UnscheduledRead(
                **u,
                medicine_name=medicines[u["medicine_id"]].display_name
                if u["medicine_id"] in medicines else None,
            )
            for u in result.get("unscheduled", [])
        ],
        as_needed=result.get("as_needed", []),
        assumptions=[AssumptionRead(**a) for a in result.get("assumptions", [])],
    )


# ---------------------------------------------------------------------------
# Propose, read, accept
# ---------------------------------------------------------------------------


def _schedules(session: Session, profile_id: int, statuses: tuple[str, ...]) -> list[DailySchedule]:
    return list(
        session.execute(
            select(DailySchedule)
            .options(selectinload(DailySchedule.entries))
            .where(DailySchedule.profile_id == profile_id, DailySchedule.status.in_(statuses))
            .order_by(DailySchedule.created_at.desc(), DailySchedule.id.desc())
        ).scalars()
    )


def _reconcile_reviews(session: Session, profile_id: int) -> None:
    """Keep a conflict review only while a live schedule still has that conflict with the
    same inputs (Requirements 16.4, 16.5)."""
    live = set()
    for schedule in _schedules(session, profile_id, ("proposed", *IN_EFFECT)):
        for conflict in (schedule.result or {}).get("conflicts", []):
            live.add((conflict["id"], conflict["inputs_hash"]))
    for review in _reviews(session, profile_id).values():
        if (review.fingerprint, review.inputs_hash) not in live:
            session.delete(review)


def propose_schedule(session: Session, profile_id: int) -> DailySchedule:
    """Store a new Proposed schedule, replacing an older proposal. The schedule in effect
    is kept until the User accepts the new one (Requirement 19.11)."""
    result = compute(session, profile_id)
    for old in _schedules(session, profile_id, ("proposed",)):
        session.delete(old)
    session.flush()
    schedule = DailySchedule(profile_id=profile_id, status="proposed", result=_result_json(result))
    session.add(schedule)
    session.flush()
    for entry in result.entries:
        session.add(
            DoseEntry(
                schedule_id=schedule.id,
                medicine_id=entry.medicine_id,
                clock_time=time(entry.clock_time // 60, entry.clock_time % 60),
                slot=entry.slot.value,
                basis=entry.basis.value,
                assumed=entry.assumed,
                dose_text=entry.dose_text,
            )
        )
    session.flush()
    session.expire(schedule, ["entries"])
    _reconcile_reviews(session, profile_id)
    session.commit()
    session.refresh(schedule)
    return schedule


def current_schedule(session: Session, profile_id: int) -> DailySchedule | None:
    """The proposal under review if one exists, otherwise the schedule in effect."""
    _profile_or_404(session, profile_id)
    proposed = _schedules(session, profile_id, ("proposed",))
    if proposed:
        return proposed[0]
    in_effect = _schedules(session, profile_id, IN_EFFECT)
    return in_effect[0] if in_effect else None


def in_effect_schedule(session: Session, profile_id: int) -> DailySchedule | None:
    in_effect = _schedules(session, profile_id, IN_EFFECT)
    return in_effect[0] if in_effect else None


def accept_schedule(session: Session, schedule_id: int, now: datetime) -> DailySchedule:
    """Accept a proposal: supersede the old schedule, cancel its future Pending events, and
    create events for the new one (Requirement 19.10). ``now`` is local wall-clock time."""
    schedule = session.get(DailySchedule, schedule_id)
    if schedule is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that schedule.", 404)
    if schedule.status != "proposed":
        raise AppError(
            ErrorCode.REQUEST_ERROR,
            "Only a proposed schedule can be accepted. Please propose a new schedule.",
            409,
        )
    profile = session.get(PatientProfile, schedule.profile_id)
    for old in _schedules(session, schedule.profile_id, IN_EFFECT):
        cancel_future_events(session, old, now)
        old.status = "superseded"
    accepted_on = now.date()
    for entry in schedule.entries:
        medicine = session.get(ConfirmedMedicine, entry.medicine_id)
        if medicine is not None and medicine.start_date is None:
            medicine.start_date = accepted_on  # duration counts from acceptance by default
    schedule.status = "accepted"
    schedule.accepted_at = utcnow()
    session.flush()
    create_events(session, schedule, profile.wake_time, now)
    session.commit()
    session.refresh(schedule)
    return schedule


# ---------------------------------------------------------------------------
# Conflict review
# ---------------------------------------------------------------------------


def mark_reviewed(session: Session, profile_id: int, fingerprint: str, note: str | None) -> None:
    _profile_or_404(session, profile_id)
    conflict = None
    for schedule in _schedules(session, profile_id, ("proposed", *IN_EFFECT)):
        conflict = next(
            (c for c in (schedule.result or {}).get("conflicts", []) if c["id"] == fingerprint),
            None,
        )
        if conflict is not None:
            break
    if conflict is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that issue.", 404)
    text = note.strip() if note and note.strip() else None
    review = _reviews(session, profile_id).get(fingerprint)
    if review is None:
        session.add(IssueReview(
            profile_id=profile_id, kind="schedule", fingerprint=fingerprint,
            inputs_hash=conflict["inputs_hash"], note=text, reviewed_at=utcnow(),
        ))
    else:
        review.inputs_hash = conflict["inputs_hash"]
        review.note = text
        review.reviewed_at = utcnow()
    session.commit()


def delete_reviews(session: Session, profile_id: int, fingerprint: str) -> int:
    result = session.execute(
        delete(IssueReview).where(
            IssueReview.profile_id == profile_id,
            IssueReview.kind == "schedule",
            IssueReview.fingerprint == fingerprint,
        )
    )
    return result.rowcount or 0
