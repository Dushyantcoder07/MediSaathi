"""Daily schedule endpoints (Requirements 19 to 21)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.reminders.events import local_now
from app.scheduling import service as schedule_service
from app.schemas.schedule import ScheduleRead
from app.vernacular.service import localize_schedule

router = APIRouter(tags=["schedule"])

Language = Literal["en", "hi", "mwr"]


@router.post("/profiles/{profile_id:int}/schedule/propose", response_model=ScheduleRead)
def propose_schedule(
    profile_id: int,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> ScheduleRead:
    schedule = schedule_service.propose_schedule(db, profile_id)
    return localize_schedule(schedule_service.to_read(db, schedule), lang)


@router.get("/profiles/{profile_id:int}/schedule", response_model=ScheduleRead | None)
def get_schedule(
    profile_id: int,
    view: Literal["current", "in_effect"] = Query(default="current"),
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> ScheduleRead | None:
    """``current``: the proposal under review, else the schedule in effect. ``in_effect``:
    the accepted (or outdated) schedule whose reminders are running. ``null`` when none."""
    if view == "in_effect":
        schedule_service.current_schedule(db, profile_id)  # 404 for an unknown profile
        schedule = schedule_service.in_effect_schedule(db, profile_id)
    else:
        schedule = schedule_service.current_schedule(db, profile_id)
    if schedule is None:
        return None
    return localize_schedule(schedule_service.to_read(db, schedule), lang)


@router.post("/schedule/{schedule_id:int}/accept", response_model=ScheduleRead)
def accept_schedule(
    schedule_id: int,
    request: Request,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> ScheduleRead:
    now = local_now(request.app.state.settings.app_timezone)
    schedule = schedule_service.accept_schedule(db, schedule_id, now)
    return localize_schedule(schedule_service.to_read(db, schedule), lang)
