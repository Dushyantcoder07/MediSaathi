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

DEMO_FILE = Path(__file__).resolve().parent.parent / "data" / "demo" / "demo_patient.json"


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


def load_demo(session: Session, accept: bool = False) -> DemoResult:
    data = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    profile: PatientProfile = create_profile(session, ProfileCreate(**data["profile"]))
    profile.is_demo = True
    session.commit()
    result = DemoResult(profile_id=profile.id)

    for rx in data["prescriptions"]:
        prescription = Prescription(
            profile_id=profile.id,
            source_type="manual",
            original_filename=rx.get("sample_file"),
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
