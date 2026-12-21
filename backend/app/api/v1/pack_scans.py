"""Pack scan upload, extraction, and applying confirmed values (Requirement 9)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.extraction.pack import pack_name_mismatch
from app.extraction.service import ExtractionFailed, extract_pack
from app.llm_gateway import LLMError, get_gateway
from app.models import PackScan
from app.ocr import OcrReadError, OcrUnavailable, get_engine, total_non_whitespace_chars
from app.review.service import get_item
from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue, Provenance
from app.schemas.lookup import PackScanApplyRequest, PackScanRead
from app.schemas.prescription import ItemRead
from app.uploads.service import UploadRejected, inspect_upload, store_upload, stored_file_path

router = APIRouter(tags=["pack-scans"])


def _pack_or_404(db: Session, pack_id: int) -> PackScan:
    pack = db.get(PackScan, pack_id)
    if pack is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that pack scan.", 404)
    return pack


def _extracted(pack: PackScan) -> dict[str, FieldValue]:
    raw = pack.extracted or {}
    return {
        name: FieldValue.model_validate(raw[name])
        for name in raw
        if isinstance(raw[name], dict)
    }


def _value(fields: dict[str, FieldValue], name: str) -> str | None:
    field = fields.get(name)
    return field.value if field is not None else None


def _mismatch(item, extracted: dict[str, FieldValue]) -> bool:
    raw = item.fields or {}

    def item_value(name: str) -> str | None:
        field = raw.get(name)
        if isinstance(field, dict):
            return field.get("value")
        if isinstance(field, FieldValue):
            return field.value
        return None

    return pack_name_mismatch(
        _value(extracted, "brand_name"),
        item_value("medicine_name"),
        item_value("brand_name"),
    )


def _read(pack: PackScan, extracted: dict[str, FieldValue], mismatch: bool) -> PackScanRead:
    return PackScanRead(
        id=pack.id,
        item_id=pack.item_id,
        status=pack.status,
        extracted=extracted,
        name_mismatch=mismatch,
        created_at=pack.created_at,
    )


@router.post("/items/{item_id:int}/pack-scans", response_model=PackScanRead, status_code=201)
async def upload_pack_scan(
    item_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PackScanRead:
    item = get_item(db, item_id)
    if item is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that medicine line.", 404)
    settings = request.app.state.settings
    data = await file.read()
    try:
        inspected = inspect_upload(data, settings)
    except UploadRejected as rejection:
        raise AppError(rejection.reason, rejection.message, 400) from None
    if inspected.kind not in {"jpeg", "png"}:
        raise AppError(
            "unsupported_type",
            "Pack photos must be JPG or PNG images.",
            400,
        )

    stored_name = store_upload(data, inspected.kind, settings.upload_dir)
    pack = PackScan(item_id=item.id, stored_path=stored_name, status="uploaded")
    db.add(pack)
    db.commit()
    db.refresh(pack)

    try:
        path = stored_file_path(stored_name, settings.upload_dir)
        if path is None:
            raise OcrReadError("stored file missing")
        result = get_engine(settings).read(path)
    except (OcrUnavailable, OcrReadError):
        pack.status = "unreadable"
        db.commit()
        raise AppError(
            "pack_unreadable",
            "We could not read this pack photo. Please take a clearer photo or enter the details by hand.",
            422,
        ) from None

    if total_non_whitespace_chars(result) < 10:
        pack.status = "unreadable"
        db.commit()
        raise AppError(
            "pack_unreadable",
            "We could not read this pack photo. Please take a clearer photo or enter the details by hand.",
            422,
        ) from None

    text = "\n".join(page.text for page in result.pages)
    pack.ocr_text = text
    gateway = get_gateway(settings)
    if not gateway.is_configured():
        pack.status = "failed"
        db.commit()
        raise AppError(
            "ai_unavailable",
            "AI extraction is not set up. Please enter the pack details by hand.",
            503,
        )
    try:
        product = extract_pack(text, gateway, settings)
    except (LLMError, ExtractionFailed):
        pack.status = "failed"
        db.commit()
        raise AppError(
            "ai_unavailable",
            "AI extraction is unavailable. Please try again or enter the pack details by hand.",
            503,
        ) from None

    pack.extracted = {
        name: value.model_dump(mode="json") for name, value in product.fields.items()
    }
    pack.status = "needs_review"
    db.commit()
    db.refresh(pack)
    extracted = product.fields
    return _read(pack, extracted, _mismatch(item, extracted))


@router.get("/pack-scans/{pack_id:int}", response_model=PackScanRead)
def get_pack_scan(pack_id: int, db: Session = Depends(get_db)) -> PackScanRead:
    pack = _pack_or_404(db, pack_id)
    item = get_item(db, pack.item_id)
    extracted = _extracted(pack)
    return _read(pack, extracted, _mismatch(item, extracted) if item else True)


@router.post("/pack-scans/{pack_id:int}/apply", response_model=ItemRead)
def apply_pack_scan(
    pack_id: int,
    payload: PackScanApplyRequest,
    db: Session = Depends(get_db),
) -> ItemRead:
    pack = _pack_or_404(db, pack_id)
    item = get_item(db, pack.item_id)
    if item is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that medicine line.", 404)
    if item.state == "accepted":
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "This medicine has already been accepted. Edit it on the medicines screen.",
            400,
        )
    extracted = _extracted(pack)
    if _mismatch(item, extracted) and not payload.confirm_mismatch:
        raise AppError(
            "pack_mismatch",
            "This pack may be a different medicine. Please confirm before applying its values.",
            409,
        )

    raw = item.fields or {}
    fields = {
        name: FieldValue.model_validate(raw[name])
        if isinstance(raw.get(name), dict)
        else FieldValue()
        for name in ITEM_FIELD_NAMES
    }
    rx_stated = dict(item.rx_stated or {})
    applied = 0
    for name in payload.fields:
        source = extracted.get(name)
        if source is None or not source.value:
            continue
        existing = fields.get(name)
        if (
            name in {"strength", "active_ingredient"}
            and existing is not None
            and existing.provenance == Provenance.PRESCRIPTION
            and existing.value
            and not rx_stated.get(name)
        ):
            rx_stated[name] = existing.value
        fields[name] = FieldValue(
            value=source.value,
            provenance=Provenance.PACK_SCAN,
            original_value=source.value,
            uncertain=False,
            confirmed=True,
            source_snippet=source.source_snippet,
        )
        applied += 1
    if applied == 0:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "None of the selected values were found on the pack.",
            400,
        )
    item.fields = {
        name: field.model_dump(mode="json") for name, field in fields.items()
    }
    item.rx_stated = rx_stated
    item.state = "pending"
    db.commit()
    db.refresh(item)
    return ItemRead.model_validate(item)