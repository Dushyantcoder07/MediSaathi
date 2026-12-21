"""Medicine instruction cards and curated phrases (Requirements 17, 18)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.instructions import InstructionsResponse, PhrasesResponse
from app.vernacular import service as vernacular_service

router = APIRouter(tags=["instructions"])

Language = Literal["en", "hi", "mwr"]


@router.get("/profiles/{profile_id:int}/instructions", response_model=InstructionsResponse)
def get_instructions(
    profile_id: int,
    request: Request,
    lang: Language = Query(default="en"),
    db: Session = Depends(get_db),
) -> InstructionsResponse:
    return vernacular_service.instruction_cards(db, profile_id, lang, request.app.state.settings)


@router.get("/phrases", response_model=PhrasesResponse)
def get_phrases(lang: Language = Query(default="en")) -> PhrasesResponse:
    return vernacular_service.phrases(lang)
