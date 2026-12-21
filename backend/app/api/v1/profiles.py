"""Patient profile endpoints (Requirement 1) and consent recording (Requirements 8.4, 27.7)."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.profiles import service as profile_service
from app.schemas.profile import (
    ConsentRequest,
    ProfileCreate,
    ProfileRead,
    ProfileUpdate,
)

router = APIRouter(prefix="/profiles", tags=["profiles"])


def _profile_or_404(db: Session, profile_id: int):
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    return profile


@router.post("", response_model=ProfileRead, status_code=201)
def create_profile(
    payload: ProfileCreate, db: Session = Depends(get_db)
) -> ProfileRead:
    return ProfileRead.model_validate(profile_service.create_profile(db, payload))


@router.get("", response_model=list[ProfileRead])
def list_profiles(db: Session = Depends(get_db)) -> list[ProfileRead]:
    return [
        ProfileRead.model_validate(profile)
        for profile in profile_service.list_profiles(db)
    ]


@router.get("/{profile_id:int}", response_model=ProfileRead)
def get_profile(profile_id: int, db: Session = Depends(get_db)) -> ProfileRead:
    return ProfileRead.model_validate(_profile_or_404(db, profile_id))


@router.put("/{profile_id:int}", response_model=ProfileRead)
def update_profile(
    profile_id: int,
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
) -> ProfileRead:
    profile = _profile_or_404(db, profile_id)
    return ProfileRead.model_validate(profile_service.update_profile(db, profile, payload))


@router.delete("/{profile_id:int}", status_code=204)
def delete_profile(
    profile_id: int, request: Request, db: Session = Depends(get_db)
) -> Response:
    profile = _profile_or_404(db, profile_id)
    profile_service.delete_profile(db, profile, request.app.state.settings.upload_dir)
    return Response(status_code=204)


@router.post("/{profile_id:int}/consents", response_model=ProfileRead)
def record_consent(
    profile_id: int,
    payload: ConsentRequest,
    db: Session = Depends(get_db),
) -> ProfileRead:
    profile = _profile_or_404(db, profile_id)
    return ProfileRead.model_validate(
        profile_service.record_consent(db, profile, payload.kind)
    )