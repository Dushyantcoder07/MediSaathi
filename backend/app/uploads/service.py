"""Upload validation and private storage.

File type is decided from the content signature, never the file name (Requirement 2.3).
Stored names are random; the original name stays only in the database and is never logged.
"""

from __future__ import annotations

import io
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image

from app.config import Settings

logger = logging.getLogger(__name__)

SUPPORTED_MESSAGE = "This file type is not supported. Please use JPG, PNG, or PDF."
UNREADABLE_MESSAGE = (
    "This file could not be opened. Please try another file or enter the medicines by hand."
)

MIME_BY_KIND = {"jpeg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}
EXTENSION_BY_KIND = {"jpeg": "jpg", "png": "png", "pdf": "pdf"}


@dataclass(frozen=True)
class InspectedFile:
    kind: str  # jpeg | png | pdf
    mime_type: str
    page_count: int


class UploadRejected(Exception):
    """A file that cannot be accepted, with a plain-language reason for the User."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason
        self.message = message


def sniff_type(first_bytes: bytes) -> str | None:
    """Return ``jpeg``, ``png``, ``pdf``, or None from the magic numbers only."""
    if first_bytes.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if first_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if first_bytes.startswith(b"%PDF-"):
        return "pdf"
    return None


def inspect_upload(data: bytes, settings: Settings) -> InspectedFile:
    """Validate size, content type, readability, and PDF page count.

    Raises :class:`UploadRejected` with a reason code and a plain message. The caller
    turns that into a per-file result; one rejected file never blocks the others.
    """
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise UploadRejected(
            "too_large",
            f"This file is larger than {settings.max_upload_mb} MB. Please choose a smaller file.",
        )
    kind = sniff_type(data[:16])
    if kind is None:
        raise UploadRejected("unsupported_type", SUPPORTED_MESSAGE)

    if kind == "pdf":
        try:
            with pymupdf.open(stream=data, filetype="pdf") as document:
                if document.needs_pass:
                    raise UploadRejected("unreadable", UNREADABLE_MESSAGE)
                pages = document.page_count
        except UploadRejected:
            raise
        except Exception:
            raise UploadRejected("unreadable", UNREADABLE_MESSAGE) from None
        if pages < 1:
            raise UploadRejected("unreadable", UNREADABLE_MESSAGE)
        if pages > settings.max_pdf_pages:
            raise UploadRejected(
                "too_many_pages",
                f"This PDF has more than {settings.max_pdf_pages} pages. "
                "Please upload a shorter file.",
            )
        return InspectedFile(kind, MIME_BY_KIND[kind], pages)

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except Exception:
        raise UploadRejected("unreadable", UNREADABLE_MESSAGE) from None
    return InspectedFile(kind, MIME_BY_KIND[kind], 1)


def store_upload(data: bytes, kind: str, upload_dir: str) -> str:
    """Write an accepted file under a random name and return the stored name."""
    directory = Path(upload_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.{EXTENSION_BY_KIND[kind]}"
    path = directory / stored_name
    with path.open("xb") as handle:
        handle.write(data)
    return stored_name


def stored_file_path(stored_path: str | None, upload_dir: str) -> Path | None:
    """Resolve a stored name inside the upload folder, or None when it is missing."""
    if not stored_path:
        return None
    candidate = Path(upload_dir) / Path(stored_path).name
    return candidate if candidate.is_file() else None


def delete_stored_file(stored_path: str | None, upload_dir: str) -> bool:
    """Delete a stored file by name. Only ever touches the configured upload folder."""
    if not stored_path:
        return False
    directory = Path(upload_dir).resolve()
    candidate = (directory / Path(stored_path).name).resolve()
    if candidate.parent != directory:
        return False
    try:
        candidate.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        logger.warning("Could not delete a stored upload")
        return False
    return True