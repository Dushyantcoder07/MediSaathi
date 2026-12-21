"""Confirmed medicine candidate and linking endpoints (Requirement 7)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.resolver import service as resolver_service
from app.review import service as review_service
from app.schemas.medicine import (
    CandidatesResponse,
    MedicineCandidate,
    MedicineLinkRequest,
    MedicineRead,
    MedicineUpdate,
)

router = APIRouter(prefix="/medicines", tags=["medicines"])


def _medicine_or_404(db: Session, medicine_id: int):
    medicine = resolver_service.get_medicine(db, medicine_id)
    if medicine is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that medicine.", 404)
    return medicine


@router.patch("/{medicine_id:int}", response_model=MedicineRead)
def update_medicine(
    medicine_id: int,
    payload: MedicineUpdate,
    db: Session = Depends(get_db),
) -> MedicineRead:
    """Edit a confirmed medicine (monitoring note, active flag, regimen fields)."""
    medicine = _medicine_or_404(db, medicine_id)
    return MedicineRead.model_validate(
        review_service.update_medicine(db, medicine, payload)
    )


@router.delete("/{medicine_id:int}", status_code=204)
def delete_medicine(
    medicine_id: int, db: Session = Depends(get_db)
) -> Response:
    medicine = _medicine_or_404(db, medicine_id)
    review_service.delete_medicine(db, medicine)
    return Response(status_code=204)


@router.get("/{medicine_id:int}/candidates", response_model=CandidatesResponse)
def get_medicine_candidates(
    medicine_id: int, db: Session = Depends(get_db)
) -> CandidatesResponse:
    """Return exact or approximate knowledge base matches; never auto-link here."""
    medicine = _medicine_or_404(db, medicine_id)
    result = resolver_service.match_for_medicine(db, medicine)
    return CandidatesResponse(
        match_type=result.match_type,
        candidates=[
            MedicineCandidate(
                kb_medicine_id=candidate.kb_medicine_id,
                brand_name=candidate.brand_name,
                manufacturer=candidate.manufacturer,
                generic_name=candidate.generic_name,
                dosage_form=candidate.dosage_form,
                score=candidate.score,
            )
            for candidate in result.candidates
        ],
    )


@router.post("/{medicine_id:int}/link", response_model=MedicineRead)
def link_medicine(
    medicine_id: int,
    body: MedicineLinkRequest,
    db: Session = Depends(get_db),
) -> MedicineRead:
    """Link a medicine to the knowledge base record the User selected."""
    medicine = _medicine_or_404(db, medicine_id)
    try:
        resolver_service.link_medicine(db, medicine, body.kb_medicine_id)
    except LookupError:
        raise AppError(
            ErrorCode.NOT_FOUND,
            "We could not find that knowledge base medicine.",
            404,
        ) from None
    db.commit()
    db.refresh(medicine)
    return MedicineRead.model_validate(medicine)