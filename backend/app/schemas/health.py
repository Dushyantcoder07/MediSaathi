"""Health endpoint schema (Req 29.7). It never contains keys or secrets."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    ocr_available: bool
    ocr_languages: list[str] = Field(default_factory=list)
    llm_configured: bool
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_providers_registered: list[str] = Field(default_factory=list)
    web_lookup_configured: bool
    search_provider: str | None = None
    kb_loaded: bool
    dataset_label: str | None = None
