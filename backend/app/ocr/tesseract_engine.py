"""OCR engine that uses Tesseract through ``pytesseract``."""

import logging
import shutil
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps

from app.config import Settings
from app.ocr import pdf
from app.ocr.base import OcrEngine
from app.ocr.types import OcrResult, OcrStatus, OcrUnavailable, PageText

logger = logging.getLogger(__name__)

# Where the Windows installer puts Tesseract when it is not on the PATH.
_WINDOWS_INSTALL_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)
_FALLBACK_LANGUAGE = "eng"
# Errors from running Tesseract: binary missing or not executable (OSError), timeout and
# Tesseract's own failures (RuntimeError).
_RUN_ERRORS = (OSError, RuntimeError)


def find_tesseract(configured: str) -> str:
    """Return the Tesseract command. ``TESSERACT_CMD`` wins; otherwise search the PATH and the
    default Windows install folders. Raises ``OcrUnavailable`` when none is found."""
    if configured:
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _WINDOWS_INSTALL_PATHS:
        if Path(candidate).is_file():
            return candidate
    raise OcrUnavailable("Tesseract is not installed. Install it or set TESSERACT_CMD.")


def installed_languages(cmd: str) -> list[str]:
    """Language data that this Tesseract installation has."""
    pytesseract.pytesseract.tesseract_cmd = cmd
    try:
        return list(pytesseract.get_languages())
    except _RUN_ERRORS as exc:
        raise OcrUnavailable("Tesseract could not be started.") from exc


def choose_languages(requested: str, installed: list[str]) -> tuple[str, ...]:
    """Keep the requested languages that are installed; use ``eng`` when none of them is.

    Raises ``OcrUnavailable`` when not even ``eng`` can be used.
    """
    wanted = [code.strip() for code in requested.split("+") if code.strip()]
    usable = tuple(code for code in wanted if code in installed)
    if usable:
        return usable
    if _FALLBACK_LANGUAGE in installed:
        return (_FALLBACK_LANGUAGE,)
    raise OcrUnavailable("Tesseract has no usable language data.")


def _prepare(image: Image.Image) -> Image.Image:
    """Grayscale with auto-contrast, which helps on photos of paper."""
    if image.mode in ("RGBA", "LA", "P"):  # transparent areas would turn black
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        background.alpha_composite(rgba)
        image = background
    return ImageOps.autocontrast(image.convert("L"))


def _text_and_confidence(data: dict) -> tuple[str, float | None]:
    """Rebuild the text from ``image_to_data`` output and average the word confidences."""
    lines: dict[tuple, list[str]] = {}
    confidences: list[float] = []
    for i, word in enumerate(data["text"]):
        word = str(word).strip()
        confidence = float(data["conf"][i])
        if not word or confidence < 0:  # -1 marks rows that are not words
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        confidences.append(confidence)

    output: list[str] = []
    previous = None
    for key, words in lines.items():
        if previous is not None and key[:2] != previous[:2]:
            output.append("")  # blank line between paragraphs
        output.append(" ".join(words))
        previous = key
    mean = round(sum(confidences) / len(confidences), 1) if confidences else None
    return "\n".join(output), mean


def recognize_image(
    image: Image.Image, *, lang: str, timeout: int, cmd: str
) -> tuple[str, float | None]:
    """Run Tesseract once on an image and return (text, mean word confidence)."""
    pytesseract.pytesseract.tesseract_cmd = cmd
    try:
        data = pytesseract.image_to_data(
            _prepare(image), lang=lang, timeout=timeout, output_type=pytesseract.Output.DICT
        )
    except _RUN_ERRORS as exc:
        raise OcrUnavailable("Text reading failed or took too long.") from exc
    return _text_and_confidence(data)


class TesseractOcrEngine(OcrEngine):
    name = "tesseract"

    def __init__(self, settings: Settings):
        self._settings = settings
        self._requested = tuple(c.strip() for c in settings.ocr_langs.split("+") if c.strip())
        self._setup: tuple[str, tuple[str, ...]] | None = None

    def _ready(self) -> tuple[str, tuple[str, ...]]:
        """Find Tesseract and the languages to use. Done once per engine, and only when OCR is
        actually needed, so a PDF with a text layer works even without Tesseract."""
        if self._setup is None:
            cmd = find_tesseract(self._settings.tesseract_cmd)
            languages = choose_languages(self._settings.ocr_langs, installed_languages(cmd))
            if languages != self._requested:
                logger.warning(
                    "OCR language data missing; using %s instead of %s",
                    "+".join(languages),
                    "+".join(self._requested),
                )
            self._setup = (cmd, languages)
        return self._setup

    def status(self) -> OcrStatus:
        try:
            _, languages = self._ready()
        except OcrUnavailable:
            return OcrStatus(self.name, False, (), self._requested, False)
        return OcrStatus(self.name, True, languages, self._requested, languages != self._requested)

    def read(self, path: str | Path) -> OcrResult:
        def ocr_image(image: Image.Image) -> tuple[str, float | None]:
            cmd, languages = self._ready()
            return recognize_image(
                image,
                lang="+".join(languages),
                timeout=self._settings.ocr_timeout_seconds,
                cmd=cmd,
            )

        if pdf.is_pdf(path):
            return pdf.read_pdf(path, ocr_image)
        text, confidence = ocr_image(pdf.open_image(path))
        return OcrResult(pages=(PageText(text=text, confidence=confidence, source="ocr"),))
