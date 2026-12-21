"""Health endpoint: what is available, without any secret values (Requirement 29.7)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.knowledge.seed import knowledge_base_loaded
from app.knowledge.service import get_dataset_label
from app.llm_gateway import get_gateway, registered_names
from app.ocr import ocr_status
from app.schemas.health import HealthResponse
from app.search_gateway import get_search_gateway

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(request: Request, db: Session = Depends(get_db)) -> HealthResponse:
    settings = request.app.state.settings
    ocr = ocr_status(settings)
    llm = get_gateway(settings)
    search = get_search_gateway(settings)
    label = get_dataset_label(db)
    return HealthResponse(
        ocr_available=ocr.available,
        ocr_languages=list(ocr.languages),
        llm_configured=llm.is_configured(),
        llm_provider=llm.provider_name or None,
        llm_model=llm.model or None,
        llm_providers_registered=registered_names(),
        web_lookup_configured=search.is_configured(),
        search_provider=settings.search_provider or None,
        kb_loaded=knowledge_base_loaded(db),
        dataset_label=label or None,
    )