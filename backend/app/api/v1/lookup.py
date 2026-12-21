"""Product detail enrichment endpoints (Requirements 8 and 9)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.lookup import service as lookup_service
from app.lookup.service import LookupUnavailable
from app.review.service import get_item
from app.schemas.lookup import (
    EnrichmentSuggestionRead,
    LookupResponse,
    SuggestionApplyRequest,
)
from app.schemas.prescription import ItemRead

router = APIRouter(tags=["lookup"])


def _item_or_404(db: Session, item_id: int):
    item = get_item(db, item_id)
    if item is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that medicine line.", 404)
    return item


def _lookup_error(reason: str) -> AppError:
    if reason == "consent_required":
        return AppError(
            "consent_required",
            "Please acknowledge the online lookup notice before searching the web.",
            403,
        )
    return AppError(
        "lookup_unavailable",
        "Online lookup is unavailable right now. You can scan the pack or enter the details by hand.",
        503,
    )


@router.post("/items/{item_id:int}/lookup", response_model=LookupResponse)
def lookup_knowledge_base(
    item_id: int, db: Session = Depends(get_db)
) -> LookupResponse:
    item = _item_or_404(db, item_id)
    suggestions = lookup_service.kb_suggestions(db, item)
    return LookupResponse(
        suggestions=[
            EnrichmentSuggestionRead.model_validate(suggestion)
            for suggestion in suggestions
        ]
    )


@router.post("/items/{item_id:int}/lookup/web", response_model=LookupResponse)
def lookup_web(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> LookupResponse:
    item = _item_or_404(db, item_id)
    try:
        suggestions = lookup_service.web_suggestions(
            db, item, request.app.state.settings
        )
    except LookupUnavailable as exc:
        raise _lookup_error(exc.reason) from None
    return LookupResponse(
        suggestions=[
            EnrichmentSuggestionRead.model_validate(suggestion)
            for suggestion in suggestions
        ]
    )


@router.post(
    "/items/{item_id:int}/suggestions/{suggestion_id:int}/apply",
    response_model=ItemRead,
)
def apply_suggestion(
    item_id: int,
    suggestion_id: int,
    payload: SuggestionApplyRequest,
    db: Session = Depends(get_db),
) -> ItemRead:
    item = _item_or_404(db, item_id)
    suggestion = lookup_service.get_suggestion(db, suggestion_id)
    if suggestion is None or suggestion.item_id != item.id:
        raise AppError(
            ErrorCode.NOT_FOUND,
            "We could not find that suggestion.",
            404,
        )
    return ItemRead.model_validate(
        lookup_service.apply_suggestion(db, item, suggestion, payload.fields)
    )