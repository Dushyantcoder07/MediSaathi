"""Load the fictional demo patient (Requirement 28.1)."""

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.demo.loader import load_demo

router = APIRouter(prefix="/demo", tags=["demo"])


class DemoLoadResponse(BaseModel):
    profile_id: int
    prescription_ids: list[int] = Field(default_factory=list)
    item_ids: list[int] = Field(default_factory=list)
    accepted_medicine_ids: list[int] = Field(default_factory=list)
    schedule_id: int | None = None


@router.post("/load", response_model=DemoLoadResponse, status_code=201)
def load_demo_patient(
    request: Request,
    accept: bool = Query(default=False, description="Accept the clear items and propose a schedule"),
    db: Session = Depends(get_db),
) -> DemoLoadResponse:
    result = load_demo(
        db, accept=accept, upload_dir=request.app.state.settings.upload_dir
    )
    return DemoLoadResponse(**result.__dict__)
