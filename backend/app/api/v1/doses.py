"""Reminder, dose status, and history endpoints (Requirements 22, 23)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.reminders import service as reminder_service
from app.reminders.events import local_now
from app.schemas.doses import (
    DoseEventRead,
    DoseHistoryResponse,
    DoseStatus,
    DoseStatusRequest,
    DoseSyncResponse,
)

router = APIRouter(tags=["doses"])


def _now_and_grace(request: Request):
    settings = request.app.state.settings
    return local_now(settings.app_timezone), settings.grace_window_minutes


@router.post("/profiles/{profile_id:int}/doses/sync", response_model=DoseSyncResponse)
def sync_doses(profile_id: int, request: Request, db: Session = Depends(get_db)) -> DoseSyncResponse:
    """Called when the app opens and on each poll: marks overdue doses Missed and extends
    the reminder events of the schedule in effect."""
    now, grace = _now_and_grace(request)
    return DoseSyncResponse(missed_count=reminder_service.sync(db, profile_id, now, grace))


@router.get("/profiles/{profile_id:int}/doses/due", response_model=list[DoseEventRead])
def due_doses(profile_id: int, request: Request, db: Session = Depends(get_db)) -> list[DoseEventRead]:
    now, grace = _now_and_grace(request)
    return reminder_service.to_read(reminder_service.due(db, profile_id, now, grace), db)


@router.get("/profiles/{profile_id:int}/doses", response_model=DoseHistoryResponse)
def dose_history(
    profile_id: int,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    medicine_id: int | None = None,
    status: DoseStatus | None = None,
    db: Session = Depends(get_db),
) -> DoseHistoryResponse:
    return reminder_service.history(
        db, profile_id, date_from=date_from, date_to=date_to, medicine_id=medicine_id,
        status=status.value if status else None,
    )


@router.post("/doses/{event_id:int}/status", response_model=DoseEventRead)
def set_dose_status(
    event_id: int, payload: DoseStatusRequest, request: Request, db: Session = Depends(get_db)
) -> DoseEventRead:
    now, grace = _now_and_grace(request)
    event = reminder_service.set_status(db, event_id, payload.status, now, grace)
    return reminder_service.to_read([event], db)[0]
