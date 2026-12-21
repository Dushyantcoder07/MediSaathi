"""The interface that every OCR engine implements."""

from abc import ABC, abstractmethod
from pathlib import Path

from app.ocr.types import OcrResult, OcrStatus


class OcrEngine(ABC):
    name: str

    @abstractmethod
    def read(self, path: str | Path) -> OcrResult:
        """Read the text of an image or PDF file, one ``PageText`` per page.

        Raises ``OcrUnavailable`` when the engine cannot run, and ``OcrReadError`` when the
        file cannot be read.
        """

    @abstractmethod
    def status(self) -> OcrStatus:
        """Report availability and languages. Never raises."""
