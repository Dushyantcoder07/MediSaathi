"""Extracted item review and acceptance endpoints (Requirement 5)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.models import PatientProfile, Prescription
from app.review import service as review_service
from app.schemas.medicine import MedicineRead
from app.schemas.prescription import ItemCreate, ItemPatch, ItemRead

router = APIRouter(tags=["items"])


def _prescription_or_404(db: Session, prescription_id: int) -> Prescription:
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that prescription.", 404)
    return prescription


def _item_or_404(db: Session, item_id: int):
    item = review_service.get_item(db, item_id)
    if item is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that medicine line.", 404)
    return item


@router.get("/prescriptions/{prescription_id:int}/items", response_model=list[ItemRead])
def get_prescription_items(
    prescription_id: int, db: Session = Depends(get_db)
) -> list[ItemRead]:
    prescription = _prescription_or_404(db, prescription_id)
    return [
        ItemRead.model_validate(item)
        for item in review_service.list_items(db, prescription.id)
    ]


@router.post(
    "/prescriptions/{prescription_id:int}/items",
    response_model=ItemRead,
    status_code=201,
)
def add_prescription_item(
    prescription_id: int,
    payload: ItemCreate,
    db: Session = Depends(get_db),
) -> ItemRead:
    prescription = _prescription_or_404(db, prescription_id)
    item = review_service.create_item(db, prescription, payload)
    return ItemRead.model_validate(item)


@router.patch("/items/{item_id:int}", response_model=ItemRead)
def patch_item(
    item_id: int,
    payload: ItemPatch,
    db: Session = Depends(get_db),
) -> ItemRead:
    item = _item_or_404(db, item_id)
    return ItemRead.model_validate(
        review_service.edit_item(db, item, payload.edits, payload.confirm)
    )


@router.delete("/items/{item_id:int}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)) -> Response:
    item = _item_or_404(db, item_id)
    db.delete(item)
    db.commit()
    return Response(status_code=204)


@router.post("/items/{item_id:int}/accept", response_model=MedicineRead)
def accept_item(item_id: int, db: Session = Depends(get_db)) -> MedicineRead:
    item = _item_or_404(db, item_id)
    medicine = review_service.accept_item(db, item)
    return MedicineRead.model_validate(medicine)


@router.get("/profiles/{profile_id:int}/medicines", response_model=list[MedicineRead])
def get_profile_medicines(
    profile_id: int, db: Session = Depends(get_db)
) -> list[MedicineRead]:
    if db.get(PatientProfile, profile_id) is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    return [
        MedicineRead.model_validate(medicine)
        for medicine in review_service.list_medicines(db, profile_id)
    ]