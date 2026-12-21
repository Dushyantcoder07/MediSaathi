"""PDF and image file helpers: page count, text layer, page rendering, and image opening.

PyMuPDF reads PDFs without any system tool. Pillow opens images.
"""

import io
from collections.abc import Callable
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps

from app.ocr.types import OcrReadError, OcrResult, PageText

# A page whose text layer has fewer non-whitespace characters than this is treated as scanned.
MIN_TEXT_LAYER_CHARS = 10
OCR_RENDER_DPI = 200
OCR_MAX_SIDE_PX = 4000
PREVIEW_DPI = 120
PREVIEW_MAX_SIDE_PX = 2000

# Takes a page image and returns (text, mean word confidence or None).
OcrImageFunction = Callable[[Image.Image], tuple[str, float | None]]


def is_pdf(path: str | Path) -> bool:
    """True when the file starts like a PDF. The file name and extension are ignored."""
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError as exc:
        raise OcrReadError("The file could not be opened.") from exc
    return b"%PDF-" in head


def _open_pdf(path: str | Path) -> pymupdf.Document:
    try:
        doc = pymupdf.open(str(path))
    except (RuntimeError, OSError, ValueError) as exc:  # PyMuPDF has several error types
        raise OcrReadError("The PDF could not be opened.") from exc
    if doc.needs_pass:
        doc.close()
        raise OcrReadError("The PDF is password protected.")
    return doc


def open_image(path: str | Path) -> Image.Image:
    """Open an image fully into memory, with the phone-camera rotation applied."""
    try:
        with Image.open(path) as img:
            img.load()
            return ImageOps.exif_transpose(img)  # returns an independent copy
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise OcrReadError("The image could not be opened.") from exc


def page_count(path: str | Path) -> int:
    """Number of pages in a PDF. Any other file counts as one page."""
    if not is_pdf(path):
        return 1
    with _open_pdf(path) as doc:
        return doc.page_count


def _non_whitespace(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def _render(doc: pymupdf.Document, index: int, dpi: int, max_side_px: int) -> pymupdf.Pixmap:
    page = doc[index]
    zoom = dpi / 72
    longest = max(page.rect.width, page.rect.height)
    if longest * zoom > max_side_px:  # a huge page must not use all the memory
        zoom = max_side_px / longest
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)


def read_pdf(path: str | Path, ocr_image: OcrImageFunction) -> OcrResult:
    """Read every page. The text layer is used when the page has one, otherwise the page is
    rendered at 200 dpi and passed to ``ocr_image`` (Requirements 3.2 and 3.3)."""
    pages: list[PageText] = []
    with _open_pdf(path) as doc:
        for index in range(doc.page_count):
            try:
                text = doc[index].get_text()
                if _non_whitespace(text) >= MIN_TEXT_LAYER_CHARS:
                    pages.append(PageText(text=text, confidence=None, source="text_layer"))
                    continue
                pix = _render(doc, index, OCR_RENDER_DPI, OCR_MAX_SIDE_PX)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            except RuntimeError as exc:
                raise OcrReadError("A page of the PDF could not be read.") from exc
            ocr_text, confidence = ocr_image(image)
            pages.append(PageText(text=ocr_text, confidence=confidence, source="ocr"))
    return OcrResult(pages=tuple(pages))


def render_page_png(path: str | Path, page_index: int) -> bytes:
    """Return one page as PNG bytes, for the preview on the review screen.

    ``page_index`` starts at 0. An image file has a single page. Whether the file is a PDF
    is decided from its content, not its name. Raises ``IndexError`` when the page does not
    exist and ``OcrReadError`` when the file cannot be read.
    """
    if page_index < 0:
        raise IndexError("page_index must not be negative")
    if is_pdf(path):
        with _open_pdf(path) as doc:
            if page_index >= doc.page_count:
                raise IndexError("page does not exist")
            try:
                return _render(doc, page_index, PREVIEW_DPI, PREVIEW_MAX_SIDE_PX).tobytes("png")
            except RuntimeError as exc:
                raise OcrReadError("The page could not be drawn.") from exc
    if page_index != 0:
        raise IndexError("page does not exist")
    image = open_image(path)
    image.thumbnail((PREVIEW_MAX_SIDE_PX, PREVIEW_MAX_SIDE_PX))
    if image.mode not in ("RGB", "RGBA", "L"):
        image = image.convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
