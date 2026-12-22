"""Load the fictional demo patient (Requirements 28.1 to 28.3).

The demo profile is marked ``is_demo``. Its prescriptions are stored as already read
(OCR text and extracted items with source snippets) so the review flow can be shown
without an OCR engine or an LLM key. Items stay in review unless ``accept`` is set; then
every item without an uncertain field is accepted, which runs the safety checks, and a
schedule is proposed. The ambiguous item always stays in review for the User.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import PatientProfile, Prescription, PrescriptionItem
from app.profiles.service import create_profile
from app.review import service as review_service
from app.scheduling import service as schedule_service
from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue, Provenance
from app.schemas.profile import ProfileCreate
from app.uploads.service import inspect_upload, store_upload

DEMO_FILE = Path(__file__).resolve().parent.parent / "data" / "demo" / "demo_patient.json"
SAMPLE_DIR = Path(__file__).resolve().parents[3] / "samples" / "prescriptions"


@dataclass
class DemoResult:
    profile_id: int
    prescription_ids: list[int] = field(default_factory=list)
    item_ids: list[int] = field(default_factory=list)
    accepted_medicine_ids: list[int] = field(default_factory=list)
    schedule_id: int | None = None


def _item_fields(spec: dict) -> dict[str, dict]:
    values = spec.get("fields", {})
    uncertain = set(spec.get("uncertain", []))
    snippet = spec.get("snippet")
    fields = {}
    for name in ITEM_FIELD_NAMES:
        value = values.get(name)
        fields[name] = FieldValue(
            value=value,
            provenance=Provenance.PRESCRIPTION,
            original_value=value,
            uncertain=name in uncertain,
            confirmed=False,
            source_snippet=snippet if value else None,
        ).model_dump(mode="json")
    return fields


def _sample_file(upload_dir: str, filename: str | None) -> tuple[str, str, int] | None:
    """Copy a synthetic sample into private storage. Returns path, mime, page count."""
    if not filename:
        return None
    source = SAMPLE_DIR / Path(filename).name
    if not source.is_file():
        return None
    try:
        data = source.read_bytes()
        inspected = inspect_upload(data, _settings_for(upload_dir))
        stored = store_upload(data, inspected.kind, upload_dir)
    except Exception:
        return None
    return stored, inspected.mime_type, inspected.page_count


def _settings_for(upload_dir: str):
    from app.config import Settings

    return Settings(upload_dir=upload_dir)


def load_demo(
    session: Session, accept: bool = False, upload_dir: str | None = None
) -> DemoResult:
    data = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    profile: PatientProfile = create_profile(session, ProfileCreate(**data["profile"]))
    profile.is_demo = True
    session.commit()
    result = DemoResult(profile_id=profile.id)

    for rx in data["prescriptions"]:
        stored = _sample_file(upload_dir, rx.get("sample_file")) if upload_dir else None
        prescription = Prescription(
            profile_id=profile.id,
            source_type="file" if stored else "manual",
            original_filename=rx.get("sample_file"),
            stored_path=stored[0] if stored else None,
            mime_type=stored[1] if stored else None,
            page_count=stored[2] if stored else None,
            status="needs_review",
            ocr_pages=[{"text": rx["ocr_text"], "confidence": None, "source": "ocr"}],
        )
        session.add(prescription)
        session.flush()
        result.prescription_ids.append(prescription.id)
        for spec in rx["items"]:
            fields = _item_fields(spec)
            item = PrescriptionItem(
                prescription_id=prescription.id,
                fields=fields,
                rx_stated={
                    k: fields[k]["value"] for k in ("strength", "active_ingredient")
                    if fields[k]["value"]
                },
                state="pending",
            )
            session.add(item)
            session.flush()
            result.item_ids.append(item.id)
    session.commit()

    if accept:
        for item_id in result.item_ids:
            item = session.get(PrescriptionItem, item_id)
            if any(f.get("uncertain") for f in item.fields.values()):
                continue  # the ambiguous item stays for the User to check
            medicine = review_service.accept_item(session, item)
            result.accepted_medicine_ids.append(medicine.id)
        result.schedule_id = schedule_service.propose_schedule(session, profile.id).id
    return result
