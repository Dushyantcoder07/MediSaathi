"""Page previews of uploaded prescriptions, so the review screen needs only <img> tags."""

from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.models import Prescription
from app.ocr import OcrReadError, render_page_png

router = APIRouter(tags=["prescriptions"])

_MAX_ID = 2**63 - 1  # larger numbers cannot exist in SQLite and would raise an error


def _not_found() -> AppError:
    return AppError(ErrorCode.NOT_FOUND, "We could not find that page.", 404)


def _stored_file(stored_path: str, upload_dir: str) -> Path | None:
    """The stored file, whether the path is kept in full or relative to the upload folder."""
    path = Path(stored_path)
    candidates = [path] if path.is_absolute() else [path, Path(upload_dir) / path]
    return next((c for c in candidates if c.is_file()), None)


@router.get("/prescriptions/{prescription_id:int}/pages/{page_number:int}.png")
def get_prescription_page(
    prescription_id: int,
    page_number: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    """Return page ``page_number`` (the first page is 1) of a prescription as a PNG."""
    prescription = db.get(Prescription, prescription_id) if prescription_id <= _MAX_ID else None
    if prescription is None or not prescription.stored_path or page_number < 1:
        raise _not_found()
    file = _stored_file(prescription.stored_path, request.app.state.settings.upload_dir)
    if file is None:
        raise _not_found()
    try:
        png = render_page_png(file, page_number - 1)
    except (IndexError, OcrReadError):
        raise _not_found() from None
    # The file name is never sent, and the image is not kept in shared caches.
    return Response(
        content=png, media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )
