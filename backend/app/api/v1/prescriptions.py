"""Prescription upload, manual entry, listing, retry, and delete (Requirement 2)."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.extraction.pipeline import process_prescription
from app.models import PackScan, PatientProfile, Prescription, PrescriptionItem
from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue, Provenance
from app.schemas.prescription import (
    ManualPrescriptionCreate,
    PrescriptionRead,
    UploadFileResult,
    UploadResponse,
)
from app.uploads.service import (
    UploadRejected,
    delete_stored_file,
    inspect_upload,
    store_upload,
)

router = APIRouter(tags=["prescriptions"])


def _profile_or_404(db: Session, profile_id: int) -> None:
    if db.get(PatientProfile, profile_id) is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)


def _prescription_or_404(db: Session, prescription_id: int) -> Prescription:
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that prescription.", 404)
    return prescription


def _display_filename(filename: str | None) -> str:
    # Browsers may send a full local path; only the final component is kept.
    name = (filename or "Unnamed file").replace("\\", "/").rsplit("/", 1)[-1]
    return name[:255] or "Unnamed file"


@router.post("/profiles/{profile_id:int}/prescriptions", response_model=UploadResponse)
async def upload_prescriptions(
    profile_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
) -> UploadResponse:
    """Accept up to the configured number of files, returning a result for each one."""
    _profile_or_404(db, profile_id)
    settings = request.app.state.settings
    results: list[UploadFileResult] = []

    for index, upload in enumerate(files):
        filename = _display_filename(upload.filename)
        if index >= settings.max_files_per_upload:
            results.append(
                UploadFileResult(
                    filename=filename,
                    status="rejected",
                    reason="too_many_files",
                    message=(
                        f"Only {settings.max_files_per_upload} files can be uploaded "
                        "at once. Please upload this file in another batch."
                    ),
                )
            )
            continue

        data = await upload.read()
        try:
            inspected = inspect_upload(data, settings)
            stored_name = store_upload(data, inspected.kind, settings.upload_dir)
        except UploadRejected as rejection:
            results.append(
                UploadFileResult(
                    filename=filename,
                    status="rejected",
                    reason=rejection.reason,
                    message=rejection.message,
                )
            )
            continue

        prescription = Prescription(
            profile_id=profile_id,
            source_type="file",
            original_filename=filename,
            stored_path=stored_name,
            mime_type=inspected.mime_type,
            page_count=inspected.page_count,
            status="uploaded",
        )
        db.add(prescription)
        db.flush()
        results.append(
            UploadFileResult(
                filename=filename,
                status="accepted",
                prescription_id=prescription.id,
            )
        )

    db.commit()
    for result in results:
        if result.status == "accepted" and result.prescription_id is not None:
            background_tasks.add_task(
                process_prescription,
                result.prescription_id,
                request.app.state.session_factory,
                settings,
            )
    return UploadResponse(results=results)


@router.post(
    "/profiles/{profile_id:int}/prescriptions/manual",
    response_model=PrescriptionRead,
    status_code=201,
)
def create_manual_prescription(
    profile_id: int,
    payload: ManualPrescriptionCreate,
    db: Session = Depends(get_db),
) -> PrescriptionRead:
    """Create a Prescription without a file (Requirement 2.8)."""
    _profile_or_404(db, profile_id)
    prescription = Prescription(
        profile_id=profile_id,
        source_type="manual",
        status="needs_review",
    )
    db.add(prescription)
    db.flush()

    for item in payload.items:
        fields: dict[str, dict] = {
            name: FieldValue(provenance=Provenance.USER_ENTERED).model_dump(mode="json")
            for name in ITEM_FIELD_NAMES
        }
        for name, value in item.fields.items():
            if value is not None and str(value).strip():
                text = str(value).strip()
                fields[name] = FieldValue(
                    value=text,
                    provenance=Provenance.USER_ENTERED,
                    original_value=text,
                    confirmed=True,
                ).model_dump(mode="json")
        rx_stated = {
            key: fields[key]["value"]
            for key in ("strength", "active_ingredient")
            if fields[key]["value"]
        }
        db.add(
            PrescriptionItem(
                prescription_id=prescription.id,
                fields=fields,
                rx_stated=rx_stated,
                state="pending",
            )
        )

    db.commit()
    db.refresh(prescription)
    return PrescriptionRead.model_validate(prescription)


@router.get(
    "/profiles/{profile_id:int}/prescriptions",
    response_model=list[PrescriptionRead],
)
def list_prescriptions(
    profile_id: int, db: Session = Depends(get_db)
) -> list[PrescriptionRead]:
    _profile_or_404(db, profile_id)
    rows = db.execute(
        select(Prescription)
        .where(Prescription.profile_id == profile_id)
        .order_by(Prescription.created_at.desc(), Prescription.id.desc())
    ).scalars()
    return [PrescriptionRead.model_validate(row) for row in rows]


@router.get("/prescriptions/{prescription_id:int}", response_model=PrescriptionRead)
def get_prescription(
    prescription_id: int, db: Session = Depends(get_db)
) -> PrescriptionRead:
    return PrescriptionRead.model_validate(_prescription_or_404(db, prescription_id))


@router.post(
    "/prescriptions/{prescription_id:int}/retry",
    response_model=PrescriptionRead,
)
def retry_prescription(
    prescription_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> PrescriptionRead:
    """Put a failed file back into the processing queue."""
    prescription = _prescription_or_404(db, prescription_id)
    if prescription.source_type == "manual":
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "This prescription was entered by hand and does not need processing.",
            400,
        )
    if prescription.status in {"reading_text", "extracting"}:
        raise AppError(
            ErrorCode.REQUEST_ERROR,
            "This prescription is already being processed. Please wait a moment.",
            409,
        )
    if prescription.status == "needs_review":
        raise AppError(
            ErrorCode.REQUEST_ERROR,
            "This prescription has already been read. Please review its medicines instead.",
            409,
        )
    for item in list(prescription.items):
        db.delete(item)
    prescription.ocr_pages = []
    prescription.status_detail = None
    prescription.status = "uploaded"
    db.commit()
    db.refresh(prescription)
    background_tasks.add_task(
        process_prescription,
        prescription.id,
        request.app.state.session_factory,
        request.app.state.settings,
    )
    return PrescriptionRead.model_validate(prescription)


@router.get("/prescriptions/{prescription_id:int}/status")
def get_prescription_status(
    prescription_id: int, db: Session = Depends(get_db)
) -> dict[str, str | int | None]:
    """Lightweight status for the upload screen's polling."""
    prescription = _prescription_or_404(db, prescription_id)
    return {
        "id": prescription.id,
        "status": prescription.status,
        "status_detail": prescription.status_detail,
    }


@router.delete("/prescriptions/{prescription_id:int}", status_code=204)
def delete_prescription(
    prescription_id: int, request: Request, db: Session = Depends(get_db)
) -> Response:
    prescription = _prescription_or_404(db, prescription_id)
    pack_paths = list(
        db.execute(
            select(PackScan.stored_path)
            .join(PrescriptionItem, PackScan.item_id == PrescriptionItem.id)
            .where(
                PrescriptionItem.prescription_id == prescription.id,
                PackScan.stored_path.is_not(None),
            )
        ).scalars()
    )
    stored_path = prescription.stored_path
    db.delete(prescription)
    db.commit()
    upload_dir = request.app.state.settings.upload_dir
    for path in [stored_path, *pack_paths]:
        delete_stored_file(path, upload_dir)
    return Response(status_code=204)