"""Dashboard endpoint (Requirement 24)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.dashboard.service import build_dashboard
from app.reminders.events import local_now
from app.schemas.dashboard import DashboardRead

router = APIRouter(tags=["dashboard"])


@router.get("/profiles/{profile_id:int}/dashboard", response_model=DashboardRead)
def get_dashboard(profile_id: int, request: Request, db: Session = Depends(get_db)) -> DashboardRead:
    settings = request.app.state.settings
    return build_dashboard(db, profile_id, local_now(settings.app_timezone),
                           settings.grace_window_minutes)
