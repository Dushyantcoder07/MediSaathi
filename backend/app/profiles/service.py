"""Patient profile persistence, validation, consent, and change effects."""

from __future__ import annotations

import importlib
import importlib.util
from datetime import time

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import AppError, ErrorCode
from app.models import (
    DailySchedule,
    PackScan,
    PatientProfile,
    Prescription,
    PrescriptionItem,
)
from app.models.common import utcnow
from app.profiles.core import validate_profile
from app.schemas.profile import ProfileCreate, ProfileUpdate
from app.uploads.service import delete_stored_file

# Fields used by the Safety Engine or the Scheduler (Requirement 1.8).
SAFETY_SCHEDULE_FIELDS = (
    "age",
    "weight_kg",
    "allergies",
    "conditions",
    "wake_time",
    "sleep_time",
    "breakfast_time",
    "lunch_time",
    "dinner_time",
)


def _as_time(value: str) -> time:
    return time(int(value[:2]), int(value[3:]))


def _validate_or_raise(payload: ProfileCreate | ProfileUpdate) -> None:
    errors = validate_profile(payload.model_dump())
    if errors:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Please check the profile details.",
            422,
            [error.as_dict() for error in errors],
        )


def _apply(profile: PatientProfile, payload: ProfileCreate | ProfileUpdate) -> None:
    profile.name = payload.name.strip()
    profile.age = payload.age
    profile.weight_kg = payload.weight_kg
    profile.preferred_language = payload.preferred_language
    profile.interface_language = payload.interface_language
    profile.instruction_language = payload.instruction_language
    profile.allergies = list(payload.allergies)
    profile.conditions = list(payload.conditions)
    profile.wake_time = _as_time(payload.wake_time)
    profile.sleep_time = _as_time(payload.sleep_time)
    profile.breakfast_time = _as_time(payload.breakfast_time)
    profile.lunch_time = _as_time(payload.lunch_time)
    profile.dinner_time = _as_time(payload.dinner_time)


def get_profile(session: Session, profile_id: int) -> PatientProfile | None:
    return session.get(PatientProfile, profile_id)


def list_profiles(session: Session) -> list[PatientProfile]:
    return list(session.execute(select(PatientProfile).order_by(PatientProfile.id)).scalars())


def create_profile(session: Session, payload: ProfileCreate) -> PatientProfile:
    _validate_or_raise(payload)
    profile = PatientProfile()
    _apply(profile, payload)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def mark_schedules_outdated(session: Session, profile_id: int) -> None:
    """An Accepted schedule stays in effect but is marked for review (Requirement 1.8)."""
    session.execute(
        update(DailySchedule)
        .where(
            DailySchedule.profile_id == profile_id,
            DailySchedule.status == "accepted",
        )
        .values(status="outdated")
    )


def _recompute_safety(session: Session, profile_id: int) -> None:
    """Call the Safety service when it exists (wired by task 14.5)."""
    if importlib.util.find_spec("app.safety.service") is None:
        return
    module = importlib.import_module("app.safety.service")
    recompute = getattr(module, "recompute_for_profile", None)
    if recompute is not None:
        recompute(session, profile_id)


def apply_change_effects(session: Session, profile_id: int) -> None:
    """Recompute safety and mark an Accepted schedule Outdated after a relevant change."""
    _recompute_safety(session, profile_id)
    mark_schedules_outdated(session, profile_id)
    session.commit()


def update_profile(
    session: Session, profile: PatientProfile, payload: ProfileUpdate
) -> PatientProfile:
    _validate_or_raise(payload)
    before = {field: getattr(profile, field) for field in SAFETY_SCHEDULE_FIELDS}
    _apply(profile, payload)
    changed = any(before[field] != getattr(profile, field) for field in SAFETY_SCHEDULE_FIELDS)
    session.commit()
    session.refresh(profile)
    if changed:
        apply_change_effects(session, profile.id)
        session.refresh(profile)
    return profile


def delete_profile(
    session: Session, profile: PatientProfile, upload_dir: str
) -> None:
    """Delete a profile and every stored file below it (Requirement 27.10)."""
    prescription_paths = list(
        session.execute(
            select(Prescription.stored_path).where(
                Prescription.profile_id == profile.id,
                Prescription.stored_path.is_not(None),
            )
        ).scalars()
    )
    pack_paths = list(
        session.execute(
            select(PackScan.stored_path)
            .join(PrescriptionItem, PackScan.item_id == PrescriptionItem.id)
            .join(Prescription, PrescriptionItem.prescription_id == Prescription.id)
            .where(
                Prescription.profile_id == profile.id,
                PackScan.stored_path.is_not(None),
            )
        ).scalars()
    )
    session.delete(profile)
    session.commit()
    # Files are removed only after the database rows are gone, so a failure never leaves
    # rows pointing at a missing file.
    for stored_path in [*prescription_paths, *pack_paths]:
        delete_stored_file(stored_path, upload_dir)


def record_consent(
    session: Session, profile: PatientProfile, kind: str
) -> PatientProfile:
    if kind == "ai":
        profile.ai_consent_at = utcnow()
    elif kind == "web":
        profile.web_consent_at = utcnow()
    else:  # the schema restricts this, but never silently ignore an unknown kind
        raise AppError(ErrorCode.VALIDATION_ERROR, "Unknown consent type.", 422)
    session.commit()
    session.refresh(profile)
    return profile