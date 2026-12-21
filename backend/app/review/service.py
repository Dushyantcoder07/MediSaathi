"""Review, acceptance, and confirmed medicine persistence."""

from __future__ import annotations

import importlib
import importlib.util
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Mapping

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.errors import AppError, ErrorCode
from app.extraction.regimen import parse_regimen
from app.models import (
    ConfirmedMedicine,
    DoseEvent,
    MedicineIngredient,
    Prescription,
    PrescriptionItem,
)
from app.profiles.service import mark_schedules_outdated
from app.resolver import service as resolver_service
from app.review.core import can_accept
from app.schemas.item_fields import ITEM_FIELD_NAMES, FieldValue, Provenance
from app.schemas.medicine import MedicineUpdate
from app.schemas.prescription import ItemCreate

_CONFIRMED_PROVENANCES = {
    Provenance.PACK_SCAN,
    Provenance.WEB_LOOKUP,
    Provenance.KNOWLEDGE_BASE,
    Provenance.USER_ENTERED,
}
_INGREDIENT_SPLIT = re.compile(r"\s*(?:;|\+|,|\band\b|\bwith\b)\s*", re.IGNORECASE)
_INGREDIENT_AMOUNT = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(mcg|µg|ug|mg|gm|g|ml|iu)?", re.IGNORECASE
)
_PER_ML = re.compile(r"/\s*(?:\d+(?:[.,]\d+)?\s*)?ml\b", re.IGNORECASE)


def _field_map(raw: Mapping[str, object] | None) -> dict[str, FieldValue]:
    fields: dict[str, FieldValue] = {}
    raw = raw or {}
    for name in ITEM_FIELD_NAMES:
        value = raw.get(name)
        if isinstance(value, FieldValue):
            fields[name] = value
        elif isinstance(value, dict):
            fields[name] = FieldValue.model_validate(value)
        else:
            fields[name] = FieldValue()
    return fields


def _store_fields(fields: Mapping[str, FieldValue]) -> dict[str, dict]:
    return {name: field.model_dump(mode="json") for name, field in fields.items()}


def get_item(session: Session, item_id: int) -> PrescriptionItem | None:
    return session.get(PrescriptionItem, item_id)


def get_medicine(session: Session, medicine_id: int) -> ConfirmedMedicine | None:
    return session.get(ConfirmedMedicine, medicine_id)


def _recompute_safety(session: Session, profile_id: int) -> None:
    """Call the Safety service when task 14.5 provides it."""
    if importlib.util.find_spec("app.safety.service") is None:
        return
    module = importlib.import_module("app.safety.service")
    recompute = getattr(module, "recompute_for_profile", None)
    if recompute is not None:
        recompute(session, profile_id)


def _after_medicine_change(session: Session, profile_id: int) -> None:
    _recompute_safety(session, profile_id)
    mark_schedules_outdated(session, profile_id)
    session.commit()


def cancel_future_pending(
    session: Session, medicine_id: int, now: datetime | None = None
) -> None:
    """Cancel future Pending dose events; history and past events are retained.

    Event times are local wall-clock times in APP_TIMEZONE, so ``now`` is too (not the
    machine's own time zone)."""
    if now is None:
        from app.config import Settings
        from app.reminders.events import local_now

        now = local_now(Settings.from_env().app_timezone)
    session.execute(
        delete(DoseEvent).where(
            DoseEvent.medicine_id == medicine_id,
            DoseEvent.status == "pending",
            DoseEvent.scheduled_time > now,
        )
    )


def create_item(
    session: Session, prescription: Prescription, payload: ItemCreate
) -> PrescriptionItem:
    fields = {
        name: FieldValue(provenance=Provenance.USER_ENTERED) for name in ITEM_FIELD_NAMES
    }
    for name, value in payload.fields.items():
        if value is not None and str(value).strip():
            text = str(value).strip()
            fields[name] = FieldValue(
                value=text,
                provenance=Provenance.USER_ENTERED,
                original_value=text,
                confirmed=True,
            )
    item = PrescriptionItem(
        prescription_id=prescription.id,
        fields=_store_fields(fields),
        rx_stated={
            name: fields[name].value
            for name in ("strength", "active_ingredient")
            if fields[name].value
        },
        state="pending",
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def edit_item(
    session: Session,
    item: PrescriptionItem,
    edits: Mapping[str, str | None],
    confirm: list[str],
) -> PrescriptionItem:
    if item.state == "accepted":
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "This medicine has already been accepted. Edit it on the medicines screen.",
            400,
        )
    fields = _field_map(item.fields)
    for name, value in edits.items():
        existing = fields.get(name, FieldValue())
        original = existing.original_value
        if original is None:
            original = existing.value
        fields[name] = FieldValue(
            value=value,
            provenance=Provenance.USER_ENTERED,
            original_value=original,
            uncertain=False,
            confirmed=True,
            source_snippet=existing.source_snippet,
            source_url=existing.source_url,
            retrieved_at=existing.retrieved_at,
        )
    for name in confirm:
        existing = fields.get(name, FieldValue())
        fields[name] = existing.model_copy(update={"confirmed": True})
    item.fields = _store_fields(fields)
    session.commit()
    session.refresh(item)
    return item


def _attention_message(field_name: str) -> str:
    if field_name == "medicine_name":
        return "Please enter the medicine name."
    return "Please check or confirm this field."


def _value(fields: Mapping[str, FieldValue], name: str) -> str | None:
    field = fields.get(name)
    return field.value if field is not None else None


def _replace_with_confirmed_ingredients(
    session: Session, medicine: ConfirmedMedicine, fields: Mapping[str, FieldValue]
) -> None:
    """Use User-confirmed pack/web/KB/typed ingredients for safety checks.

    The resolver may also link a knowledge base record, but a value the User confirmed
    from a pack, a web page, the knowledge base, or their own typing is the authoritative
    ingredient list. Replacing (rather than adding) avoids double-counting exposure.
    """
    field = fields.get("active_ingredient")
    if (
        field is None
        or not field.value
        or field.provenance not in _CONFIRMED_PROVENANCES
    ):
        return
    index = resolver_service.build_knowledge_index(session)
    for row in list(medicine.ingredients):
        session.delete(row)
    session.flush()
    for part in _INGREDIENT_SPLIT.split(field.value):
        part = part.strip()
        if not part:
            continue
        match = _INGREDIENT_AMOUNT.search(part)
        value = None
        unit = None
        name = part
        if match is not None:
            raw_unit = match.group(2)
            # Do not read the digits in names such as "Vitamin B12" as a strength.
            embedded = (
                raw_unit is None
                and match.start() > 0
                and part[match.start() - 1].isalnum()
            )
            if embedded:
                match = None
        if match is not None:
            try:
                value = Decimal(match.group(1).replace(",", "."))
            except InvalidOperation:
                value = None
            unit = match.group(2).casefold() if match.group(2) else None
            name = f"{part[: match.start()]} {part[match.end():]}".strip(" -")
        if not name:
            continue
        canonical = resolver_service.core.canonicalize_ingredient(name, index)
        basis = None
        if value is not None:
            basis = "per_ml" if _PER_ML.search(part) else "per_unit"
        session.add(
            MedicineIngredient(
                medicine_id=medicine.id,
                name_raw=name,
                canonical_ingredient_id=canonical.ingredient_id,
                strength_value=value,
                strength_unit=unit,
                strength_basis=basis,
                provenance=field.provenance.value,
            )
        )
    session.flush()
    session.expire(medicine, ["ingredients"])


def accept_item(session: Session, item: PrescriptionItem) -> ConfirmedMedicine:
    if item.state == "accepted":
        raise AppError(
            ErrorCode.REQUEST_ERROR,
            "This medicine has already been accepted.",
            409,
        )
    fields = _field_map(item.fields)
    allowed, needs_attention = can_accept(fields)
    if not allowed:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Some fields need your attention before this medicine can be accepted.",
            422,
            [
                {"field": name, "message": _attention_message(name)}
                for name in needs_attention
            ],
        )

    parsed = parse_regimen(fields)
    quantity = parsed.quantity
    frequency = parsed.frequency
    duration = parsed.duration
    display_name = (_value(fields, "medicine_name") or _value(fields, "brand_name") or "").strip()
    prescription = session.get(Prescription, item.prescription_id)
    if prescription is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that prescription.", 404)
    medicine = ConfirmedMedicine(
        profile_id=prescription.profile_id,
        prescription_id=item.prescription_id,
        item_id=item.id,
        display_name=display_name,
        brand_name=_value(fields, "brand_name"),
        manufacturer=_value(fields, "manufacturer"),
        dosage_form=_value(fields, "dosage_form"),
        rx_strength_text=item.rx_stated.get("strength") or _value(fields, "strength"),
        rx_ingredient_text=item.rx_stated.get("active_ingredient")
        or _value(fields, "active_ingredient"),
        dose_text=_value(fields, "dose_quantity"),
        units_per_dose=quantity.value,
        dose_unit=quantity.unit,
        frequency_kind=frequency.kind.value,
        frequency_text=_value(fields, "frequency"),
        pattern=[float(value) for value in frequency.pattern] or None,
        fixed_times=list(frequency.fixed_times) or None,
        interval_hours=frequency.interval_hours,
        doses_per_day=frequency.doses_per_day,
        meal_relation=parsed.meal_relation.value,
        duration_days=duration.days,
        duration_ongoing=duration.ongoing,
        special_instructions=_value(fields, "special_instructions"),
        doctor_name=_value(fields, "doctor_name"),
        active=True,
        parse_status=parsed.parse_status,
    )
    session.add(medicine)
    session.flush()
    resolver_service.resolve_medicine(session, medicine)
    _replace_with_confirmed_ingredients(session, medicine, fields)
    item.state = "accepted"
    session.commit()
    session.refresh(medicine)
    _after_medicine_change(session, medicine.profile_id)
    session.refresh(medicine)
    return medicine


def list_items(session: Session, prescription_id: int) -> list[PrescriptionItem]:
    return list(
        session.execute(
            select(PrescriptionItem)
            .where(PrescriptionItem.prescription_id == prescription_id)
            .order_by(PrescriptionItem.id)
        ).scalars()
    )


def list_medicines(session: Session, profile_id: int) -> list[ConfirmedMedicine]:
    return list(
        session.execute(
            select(ConfirmedMedicine)
            .where(ConfirmedMedicine.profile_id == profile_id)
            .order_by(ConfirmedMedicine.id)
        ).scalars()
    )


def update_medicine(
    session: Session, medicine: ConfirmedMedicine, payload: MedicineUpdate
) -> ConfirmedMedicine:
    fields_set = payload.model_fields_set
    data = payload.model_dump(exclude_unset=True)

    if "display_name" in fields_set:
        name = (data.get("display_name") or "").strip()
        if not name:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Please enter the medicine name.",
                422,
                [{"field": "display_name", "message": "Please enter the medicine name."}],
            )
        data["display_name"] = name

    for name, value in data.items():
        setattr(medicine, name, value)

    if "dose_text" in fields_set and "units_per_dose" not in fields_set:
        from app.regimen import parse_dose_quantity

        quantity = parse_dose_quantity(medicine.dose_text)
        medicine.units_per_dose = quantity.value
        if "dose_unit" not in fields_set:
            medicine.dose_unit = quantity.unit

    if "frequency_text" in fields_set:
        from app.regimen import parse_frequency

        frequency = parse_frequency(medicine.frequency_text)
        if "frequency_kind" not in fields_set:
            medicine.frequency_kind = frequency.kind.value
        if "pattern" not in fields_set:
            medicine.pattern = [float(value) for value in frequency.pattern] or None
        if "fixed_times" not in fields_set:
            medicine.fixed_times = list(frequency.fixed_times) or None
        if "interval_hours" not in fields_set:
            medicine.interval_hours = frequency.interval_hours
        if "doses_per_day" not in fields_set:
            medicine.doses_per_day = frequency.doses_per_day

    name_changed = "display_name" in fields_set
    if name_changed:
        resolver_service.unlink_medicine(session, medicine)
        resolver_service.resolve_medicine(session, medicine)

    if "active" in fields_set and not medicine.active:
        cancel_future_pending(session, medicine.id)

    session.commit()
    session.refresh(medicine)
    _after_medicine_change(session, medicine.profile_id)
    session.refresh(medicine)
    return medicine


def delete_medicine(session: Session, medicine: ConfirmedMedicine) -> None:
    profile_id = medicine.profile_id
    cancel_future_pending(session, medicine.id)
    session.delete(medicine)
    session.commit()
    _after_medicine_change(session, profile_id)