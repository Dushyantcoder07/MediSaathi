"""Tests for the application ORM models: table set, delete cascade, and dose event uniqueness."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, init_db, make_engine, make_session_factory
from app.models import (
    ConfirmedMedicine,
    DailySchedule,
    DoseEntry,
    DoseEvent,
    DoseEventLog,
    EnrichmentSuggestion,
    IssueReview,
    LookupCache,
    MedicineIngredient,
    PackScan,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    SafetyRun,
    TranslationCache,
)

EXPECTED_TABLES = {
    "patient_profile",
    "prescription",
    "prescription_item",
    "pack_scan",
    "enrichment_suggestion",
    "lookup_cache",
    "confirmed_medicine",
    "medicine_ingredient",
    "safety_run",
    "issue_review",
    "daily_schedule",
    "dose_entry",
    "dose_event",
    "dose_event_log",
    "translation_cache",
}
# Everything except the two caches belongs to a profile and must go when the profile goes.
PROFILE_TABLES = sorted(EXPECTED_TABLES - {"lookup_cache", "translation_cache"})


@pytest.fixture
def engine():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    yield engine
    engine.dispose()


def _row_count(session: Session, table_name: str) -> int:
    table = Base.metadata.tables[table_name]
    return session.execute(select(func.count()).select_from(table)).scalar_one()


def _profile(name: str) -> PatientProfile:
    return PatientProfile(
        name=name,
        age=72,
        weight_kg=Decimal("61.5"),
        preferred_language="hi",
        allergies=["penicillin"],
        conditions=["diabetes"],
        wake_time=time(7, 0),
        sleep_time=time(22, 0),
        breakfast_time=time(8, 0),
        lunch_time=time(13, 0),
        dinner_time=time(20, 0),
        is_demo=True,
    )


def _build_graph(session: Session, name: str) -> int:
    """Insert one row in every profile-owned table. Returns the profile id."""
    profile = _profile(name)
    session.add(profile)
    session.flush()

    prescription = Prescription(
        profile_id=profile.id,
        source_type="file",
        original_filename="rx.jpg",
        stored_path="storage/uploads/abc.jpg",
        mime_type="image/jpeg",
        page_count=1,
        ocr_pages=[{"text": "Tab Dolo 650", "confidence": 88.5, "source": "ocr"}],
    )
    session.add(prescription)
    session.flush()

    item = PrescriptionItem(
        prescription_id=prescription.id,
        fields={"medicine_name": {"value": "Dolo 650", "uncertain": False}},
        rx_stated={"strength": "650 mg"},
    )
    session.add(item)
    session.flush()
    session.add_all(
        [
            PackScan(item_id=item.id, ocr_text="Dolo 650", extracted={"strength": "650 mg"}),
            EnrichmentSuggestion(
                item_id=item.id,
                source_type="kb",
                payload={"strength": "650 mg"},
                match_score=0.92,
            ),
        ]
    )

    medicine = ConfirmedMedicine(
        profile_id=profile.id,
        prescription_id=prescription.id,
        item_id=item.id,
        display_name="Dolo 650",
        kb_medicine_id=None,
        units_per_dose=Decimal("0.5"),
        pattern=[1, 0, 1],
        doses_per_day=2,
        start_date=date(2025, 1, 6),
    )
    session.add(medicine)
    session.flush()
    session.add(
        MedicineIngredient(
            medicine_id=medicine.id,
            name_raw="paracetamol",
            strength_value=Decimal("650"),
            strength_unit="mg",
            strength_basis="per_unit",
            provenance="Knowledge_Base",
        )
    )

    session.add(SafetyRun(profile_id=profile.id, findings=[], coverage={}, inputs_hash="a" * 64))
    session.add(
        IssueReview(
            profile_id=profile.id,
            kind="safety",
            fingerprint="f" * 64,
            inputs_hash="a" * 64,
            note="Asked the pharmacist",
        )
    )

    schedule = DailySchedule(profile_id=profile.id, status="accepted", result={"conflicts": []})
    session.add(schedule)
    session.flush()
    entry = DoseEntry(
        schedule_id=schedule.id,
        medicine_id=medicine.id,
        clock_time=time(8, 30),
        slot="after_breakfast",
        basis="meal_rule",
        dose_text="1 tablet",
    )
    session.add(entry)
    session.flush()
    event = DoseEvent(
        profile_id=profile.id,
        entry_id=entry.id,
        medicine_id=medicine.id,
        local_date=date(2025, 1, 6),
        scheduled_time=datetime(2025, 1, 6, 8, 30),
    )
    session.add(event)
    session.flush()
    session.add(DoseEventLog(event_id=event.id, old_status="pending", new_status="taken"))

    # Caches are not owned by a profile.
    session.merge(LookupCache(key="k" * 64, payload={"hits": []}))
    session.merge(TranslationCache(hash="h" * 64, language="hi", text="नमस्ते"))
    session.commit()
    return profile.id


def _load_everything(profile: PatientProfile) -> None:
    """Touch every relationship so the ORM holds all children in memory."""
    for prescription in profile.prescriptions:
        for item in prescription.items:
            list(item.pack_scans)
            list(item.suggestions)
    for medicine in profile.medicines:
        list(medicine.ingredients)
    list(profile.safety_runs)
    list(profile.issue_reviews)
    for schedule in profile.schedules:
        for entry in schedule.entries:
            for event in entry.events:
                list(event.logs)


def test_all_fifteen_application_tables_exist(engine):
    from sqlalchemy import inspect

    names = set(inspect(engine).get_table_names())
    assert len(EXPECTED_TABLES) == 15
    assert EXPECTED_TABLES <= names


def test_models_store_json_decimal_and_time_values(engine):
    with Session(engine) as session:
        profile_id = _build_graph(session, "Asha Devi")
    with Session(engine) as session:
        profile = session.get(PatientProfile, profile_id)
        assert profile.allergies == ["penicillin"]
        assert profile.weight_kg == Decimal("61.50")
        assert profile.wake_time == time(7, 0)
        medicine = profile.medicines[0]
        assert medicine.pattern == [1, 0, 1]
        assert medicine.units_per_dose == Decimal("0.5")
        assert medicine.active is True
        assert medicine.ingredients[0].strength_value == Decimal("650")
        assert profile.prescriptions[0].status == "uploaded"
        assert profile.prescriptions[0].ocr_pages[0]["confidence"] == 88.5
        assert profile.schedules[0].entries[0].events[0].status == "pending"


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("mode", ["sql_delete", "orm_unloaded", "orm_loaded"])
def test_deleting_a_profile_removes_all_its_rows(engine, mode):
    with Session(engine) as session:
        doomed_id = _build_graph(session, "Doomed Patient")
        other_id = _build_graph(session, "Other Patient")
        counts_before = {name: _row_count(session, name) for name in PROFILE_TABLES}
        assert all(count == 2 for count in counts_before.values()), counts_before

    with Session(engine) as session:
        if mode == "sql_delete":
            session.execute(delete(PatientProfile).where(PatientProfile.id == doomed_id))
        else:
            profile = session.get(PatientProfile, doomed_id)
            if mode == "orm_loaded":
                _load_everything(profile)
            session.delete(profile)
        session.commit()

    with Session(engine) as session:
        # Exactly one profile's rows remain in every table, and they belong to the other profile.
        for name in PROFILE_TABLES:
            assert _row_count(session, name) == 1, name
        assert session.get(PatientProfile, doomed_id) is None
        assert session.get(PatientProfile, other_id) is not None

        # Now delete the second profile: nothing may remain anywhere in the profile tables.
        session.delete(session.get(PatientProfile, other_id))
        session.commit()
        for name in PROFILE_TABLES:
            assert _row_count(session, name) == 0, name
        # The caches are not tied to a profile.
        assert _row_count(session, "lookup_cache") == 1
        assert _row_count(session, "translation_cache") == 1


def test_dose_event_rejects_duplicate_entry_and_date(engine):
    with Session(engine) as session:
        _build_graph(session, "Asha Devi")
        event = session.execute(select(DoseEvent)).scalar_one()

        # Another date for the same entry is fine.
        session.add(
            DoseEvent(
                profile_id=event.profile_id,
                entry_id=event.entry_id,
                medicine_id=event.medicine_id,
                local_date=date(2025, 1, 7),
                scheduled_time=datetime(2025, 1, 7, 8, 30),
            )
        )
        session.commit()

        session.add(
            DoseEvent(
                profile_id=event.profile_id,
                entry_id=event.entry_id,
                medicine_id=event.medicine_id,
                local_date=event.local_date,
                scheduled_time=datetime(2025, 1, 6, 9, 0),
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        assert _row_count(session, "dose_event") == 2


def test_deleting_a_prescription_keeps_the_confirmed_medicine(engine):
    with Session(engine) as session:
        profile_id = _build_graph(session, "Asha Devi")
    with Session(engine) as session:
        profile = session.get(PatientProfile, profile_id)
        session.delete(profile.prescriptions[0])
        session.commit()
        assert _row_count(session, "prescription_item") == 0
        assert _row_count(session, "pack_scan") == 0
        medicine = session.execute(select(ConfirmedMedicine)).scalar_one()
        assert medicine.prescription_id is None
        assert medicine.item_id is None
        assert _row_count(session, "dose_event") == 1


def test_foreign_keys_are_enforced(engine):
    factory = make_session_factory(engine)
    with factory() as session:
        session.add(Prescription(profile_id=999, source_type="manual"))
        with pytest.raises(IntegrityError):
            session.commit()
