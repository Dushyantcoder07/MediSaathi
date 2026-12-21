"""JSON schemas sent to the LLM for structured output."""

from __future__ import annotations

from app.schemas.llm_outputs import (
    PackScanOutput,
    PrescriptionExtractionOutput,
    WebProductDetailsOutput,
)

PRESCRIPTION_SCHEMA = PrescriptionExtractionOutput.model_json_schema()
PACK_SCHEMA = PackScanOutput.model_json_schema()
WEB_PRODUCT_SCHEMA = WebProductDetailsOutput.model_json_schema()