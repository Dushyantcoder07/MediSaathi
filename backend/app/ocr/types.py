"""Result types and errors shared by every OCR engine."""

from dataclasses import dataclass
from typing import Literal

PageSource = Literal["text_layer", "ocr"]


class OcrUnavailable(Exception):
    """The OCR engine is not installed, not configured, or failed while running.

    The API maps this to "text reading is unavailable" and offers manual entry (Requirement 3.6).
    """


class OcrReadError(Exception):
    """The file itself cannot be read: corrupted, password protected, or missing.

    This is different from ``OcrUnavailable``: the engine works, but this file does not.
    """


@dataclass(frozen=True)
class PageText:
    """The text of one page.

    ``confidence`` is the mean word confidence on Tesseract's own 0 to 100 scale. It is
    ``None`` for text read from a PDF text layer, and when no words were recognised.
    """

    text: str
    confidence: float | None
    source: PageSource


@dataclass(frozen=True)
class OcrResult:
    pages: tuple[PageText, ...]


@dataclass(frozen=True)
class OcrStatus:
    """What the health endpoint reports about OCR."""

    engine: str
    available: bool
    languages: tuple[str, ...]  # languages actually used (empty when unavailable)
    requested_languages: tuple[str, ...]
    fallback: bool  # True when some requested language data is missing


def total_non_whitespace_chars(result: OcrResult) -> int:
    """Count the characters that are not whitespace, over all pages."""
    return sum(1 for page in result.pages for ch in page.text if not ch.isspace())
