"""OCR: text from prescription images and PDFs behind the ``OcrEngine`` interface.

Callers use only this public API. ``OCR_ENGINE`` selects the engine; Tesseract is the default.
"""

from app.config import Settings
from app.ocr import registry
from app.ocr.base import OcrEngine
from app.ocr.pdf import page_count, render_page_png
from app.ocr.registry import UnknownOcrEngine
from app.ocr.tesseract_engine import TesseractOcrEngine
from app.ocr.types import (
    OcrReadError,
    OcrResult,
    OcrStatus,
    OcrUnavailable,
    PageText,
    total_non_whitespace_chars,
)

registry.register(TesseractOcrEngine.name, TesseractOcrEngine)


def get_engine(settings: Settings | None = None) -> OcrEngine:
    """Return the engine named by ``OCR_ENGINE``. Raises ``OcrUnavailable`` for an unknown name."""
    settings = settings or Settings.from_env()
    return registry.create(settings.ocr_engine, settings)


def ocr_status(settings: Settings | None = None) -> OcrStatus:
    """Availability and languages of the configured engine. Never raises."""
    settings = settings or Settings.from_env()
    try:
        return get_engine(settings).status()
    except OcrUnavailable:
        return OcrStatus(settings.ocr_engine, False, (), (), False)


__all__ = [
    "OcrEngine",
    "OcrReadError",
    "OcrResult",
    "OcrStatus",
    "OcrUnavailable",
    "PageText",
    "TesseractOcrEngine",
    "UnknownOcrEngine",
    "get_engine",
    "ocr_status",
    "page_count",
    "registry",
    "render_page_png",
    "total_non_whitespace_chars",
]
