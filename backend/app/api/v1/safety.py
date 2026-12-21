"""Medicine safety analysis and issue review endpoints (Requirements 10 to 16).

There is no endpoint that changes, stops, or substitutes a medicine because of a finding
(Requirement 15.7).
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.safety import service as safety_service
from app.scheduling import service as schedule_service
from app.schemas.safety import ReviewRequest, SafetyAnalysisResponse
from app.vernacular.service import localize_analysis

router = APIRouter(prefix="/profiles", tags=["safety"])

Language = Literal["en", "hi", "mwr"]


@router.post("/{profile_id:int}/safety/analyze", response_model=SafetyAnalysisResponse)
def analyze_safety(
    profile_id: int,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> SafetyAnalysisResponse:
    safety_service.recompute_for_profile(db, profile_id)
    db.commit()
    return localize_analysis(safety_service.get_analysis(db, profile_id), lang)


@router.get("/{profile_id:int}/safety", response_model=SafetyAnalysisResponse)
def get_safety(
    profile_id: int,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> SafetyAnalysisResponse:
    """Stored findings with review state and display text in ``lang``."""
    return localize_analysis(safety_service.get_analysis(db, profile_id), lang)


@router.post("/{profile_id:int}/issues/review", response_model=SafetyAnalysisResponse)
def review_issue(
    profile_id: int,
    payload: ReviewRequest,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> SafetyAnalysisResponse:
    """Mark a Safety_Finding (``kind=safety``) or a Schedule_Conflict (``kind=schedule``) as
    reviewed. Returns the safety analysis; schedule state is read from the schedule view."""
    if payload.kind == "schedule":
        schedule_service.mark_reviewed(db, profile_id, payload.fingerprint, payload.note)
    else:
        safety_service.mark_reviewed(db, profile_id, payload.fingerprint, payload.note)
    return localize_analysis(safety_service.get_analysis(db, profile_id), lang)


@router.delete("/{profile_id:int}/issues/review/{key}", status_code=204)
def reopen_issue(profile_id: int, key: str, db: Session = Depends(get_db)) -> Response:
    """Set a reviewed finding or conflict back to Open."""
    if schedule_service.delete_reviews(db, profile_id, key):
        db.commit()
        return Response(status_code=204)
    safety_service.reopen(db, profile_id, key)
    return Response(status_code=204)
