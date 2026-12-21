"""Tests for the Pydantic schemas in app/schemas."""

import importlib
import json
import pkgutil
from datetime import date, datetime, time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from sqlalchemy import inspect

import app.schemas as schemas_package
from app.config import Settings
from app.errors import ErrorCode, error_response
from app.main import create_app
from app.models import (
    ConfirmedMedicine,
    DoseEntry,
    DoseEvent,
    EnrichmentSuggestion,
    MedicineIngredient,
    PackScan,
    PatientProfile,
    Prescription,
    PrescriptionItem,
)
from app.schemas.common import ErrorBody, ErrorField, ErrorResponse
from app.schemas.doses import DoseEventRead, DoseStatusRequest
from app.schemas.item_fields import (
    ITEM_FIELD_NAMES,
    PRODUCT_DETAIL_FIELD_NAMES,
    REGIMEN_FIELD_NAMES,
    FieldValue,
    Provenance,
)
from app.schemas.llm_outputs import (
    PackScanOutput,
    PrescriptionExtractionOutput,
    PrescriptionItemOutput,
    WebProductDetailsOutput,
)
from app.schemas.lookup import (
    EnrichmentSuggestionRead,
    PackScanApplyRequest,
    PackScanRead,
    ProductDetails,
    SuggestionApplyRequest,
)
from app.schemas.medicine import MedicineIngredientRead, MedicineRead
from app.schemas.prescription import (
    ItemCreate,
    ItemPatch,
    ItemRead,
    PrescriptionRead,
)
from app.schemas.profile import ProfileCreate, ProfileRead
from app.schemas.schedule import DoseEntryRead

# ---------------------------------------------------------------------------
# FieldValue
# ---------------------------------------------------------------------------


def test_field_value_defaults():
    field = FieldValue()
    assert field.value is None
    assert field.provenance == Provenance.PRESCRIPTION
    assert field.original_value is None
    assert field.uncertain is False
    assert field.confirmed is False
    assert field.source_snippet is None
    assert field.source_url is None
    assert field.retrieved_at is None


def test_provenance_labels():
    assert {p.value for p in Provenance} == {
        "Prescription",
        "Pack_Scan",
        "Knowledge_Base",
        "Web_Lookup",
        "User_Entered",
    }


def test_field_value_json_round_trip():
    field = FieldValue(
        value="650 mg",
        provenance=Provenance.WEB_LOOKUP,
        original_value="500 mg",
        uncertain=True,
        confirmed=True,
        source_snippet="Dolo 650 tab",
        source_url="https://example.org/dolo",
        retrieved_at=datetime(2026, 1, 5, 10, 30),
    )
    text = field.model_dump_json()
    assert json.loads(text)["provenance"] == "Web_Lookup"
    assert FieldValue.model_validate_json(text) == field


def test_field_value_rejects_unknown_provenance():
    with pytest.raises(ValidationError):
        FieldValue(provenance="Guess")


def test_field_name_groups_do_not_overlap():
    assert set(PRODUCT_DETAIL_FIELD_NAMES) <= set(ITEM_FIELD_NAMES)
    assert set(REGIMEN_FIELD_NAMES) <= set(ITEM_FIELD_NAMES)
    assert not set(PRODUCT_DETAIL_FIELD_NAMES) & set(REGIMEN_FIELD_NAMES)


# ---------------------------------------------------------------------------
# LLM output models
# ---------------------------------------------------------------------------

LLM_MODELS = [PrescriptionExtractionOutput, PackScanOutput, WebProductDetailsOutput]


@pytest.mark.parametrize("model", LLM_MODELS)
def test_llm_models_reject_unknown_top_level_key(model):
    with pytest.raises(ValidationError):
        model.model_validate({"invented_key": "x"})


def test_llm_models_reject_unknown_nested_keys():
    with pytest.raises(ValidationError):
        PrescriptionItemOutput.model_validate({"medicine_name": {"value": "A", "extra": 1}})
    with pytest.raises(ValidationError):
        PackScanOutput.model_validate({"ingredients": [{"name": "A", "dose": "1"}]})


@pytest.mark.parametrize("model", [PackScanOutput, WebProductDetailsOutput])
@pytest.mark.parametrize("regimen_field", REGIMEN_FIELD_NAMES)
def test_product_detail_outputs_reject_regimen_fields(model, regimen_field):
    payload = {"strength": {"value": "500 mg"}, regimen_field: {"value": "1-0-1"}}
    with pytest.raises(ValidationError):
        model.model_validate(payload)
    assert regimen_field not in model.model_fields


def test_pack_scan_payload_with_frequency_and_dose_quantity_is_rejected():
    with pytest.raises(ValidationError):
        PackScanOutput.model_validate(
            {"brand_name": {"value": "Dolo"}, "frequency": {"value": "twice daily"}}
        )
    with pytest.raises(ValidationError):
        PackScanOutput.model_validate({"dose_quantity": {"value": "2"}})


def test_valid_pack_scan_payload_parses():
    result = PackScanOutput.model_validate(
        {
            "brand_name": {"value": "Dolo 650", "source_text": "DOLO 650", "confidence": 0.9},
            "manufacturer": None,
            "ingredients": [
                {"name": "Paracetamol", "strength": "650 mg", "source_text": "Paracetamol IP 650 mg"}
            ],
        }
    )
    assert result.brand_name.value == "Dolo 650"
    assert result.manufacturer is None
    assert result.ingredients[0].strength == "650 mg"


def test_prescription_item_payload_with_null_fields_parses():
    payload = {
        "items": [
            {
                "medicine_name": {"value": "Dolo 650", "source_text": "Dolo 650 tab", "confidence": 0.95},
                "brand_name": None,
                "manufacturer": {"value": None, "source_text": None, "confidence": None},
                "frequency": {"value": "1-0-1"},
                "doctor_name": None,
            },
            {},
        ]
    }
    result = PrescriptionExtractionOutput.model_validate(payload)
    assert len(result.items) == 2
    first = result.items[0]
    assert first.medicine_name.value == "Dolo 650"
    assert first.brand_name is None
    assert first.manufacturer.value is None
    assert first.frequency.confidence is None
    assert result.items[1].medicine_name is None


def test_null_or_missing_items_list_means_no_items():
    assert PrescriptionExtractionOutput.model_validate({"items": None}).items == []
    assert PrescriptionExtractionOutput.model_validate({}).items == []


def test_llm_numbers_are_accepted_as_text_but_booleans_are_not():
    parsed = PrescriptionItemOutput.model_validate(
        {"dose_quantity": {"value": 1, "source_text": 1.5, "confidence": 1}}
    )
    assert parsed.dose_quantity.value == "1"
    assert parsed.dose_quantity.source_text == "1.5"
    with pytest.raises(ValidationError):
        PrescriptionItemOutput.model_validate({"dose_quantity": {"value": True}})


@pytest.mark.parametrize("bad", [-0.01, 1.01, 5, -1])
def test_confidence_outside_zero_to_one_is_rejected(bad):
    with pytest.raises(ValidationError):
        PrescriptionItemOutput.model_validate({"strength": {"value": "5 mg", "confidence": bad}})
    with pytest.raises(ValidationError):
        PackScanOutput.model_validate({"ingredients": [{"name": "A", "confidence": bad}]})


@pytest.mark.parametrize("good", [0, 0.0, 0.6, 1, 1.0])
def test_confidence_boundaries_are_accepted(good):
    parsed = PrescriptionItemOutput.model_validate({"strength": {"value": "5 mg", "confidence": good}})
    assert parsed.strength.confidence == good


def test_llm_output_json_schemas_forbid_extra_keys():
    for model in LLM_MODELS:
        assert model.model_json_schema()["additionalProperties"] is False


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


def valid_profile_payload(**changes):
    payload = {
        "name": "Asha Devi",
        "age": 72,
        "weight_kg": 58.5,
        "preferred_language": "hi",
        "allergies": ["penicillin"],
        "conditions": ["diabetes"],
        "wake_time": "07:00",
        "breakfast_time": "08:00",
        "lunch_time": "13:00",
        "dinner_time": "20:00",
        "sleep_time": "22:00",
    }
    payload.update(changes)
    return payload


def test_profile_accepts_valid_payload_and_applies_defaults():
    profile = ProfileCreate.model_validate(valid_profile_payload())
    assert profile.interface_language == "en"
    assert profile.instruction_language == "en"
    assert profile.wake_time == "07:00"
    minimal = ProfileCreate.model_validate(
        valid_profile_payload(weight_kg=None, allergies=[], conditions=[], sleep_time="00:30")
    )
    assert minimal.weight_kg is None
    assert minimal.sleep_time == "00:30"  # a sleep time after midnight is a valid time


@pytest.mark.parametrize(
    "bad_time", ["7:30", "24:00", "07:60", "0730", "abc", "07:30:00", "07:3", "", " 07:30", 730]
)
@pytest.mark.parametrize(
    "field", ["wake_time", "sleep_time", "breakfast_time", "lunch_time", "dinner_time"]
)
def test_profile_rejects_malformed_time(field, bad_time):
    with pytest.raises(ValidationError) as exc_info:
        ProfileCreate.model_validate(valid_profile_payload(**{field: bad_time}))
    assert exc_info.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("missing", ["name", "age", "preferred_language", "wake_time", "dinner_time"])
def test_profile_requires_core_fields(missing):
    payload = valid_profile_payload()
    del payload[missing]
    with pytest.raises(ValidationError) as exc_info:
        ProfileCreate.model_validate(payload)
    assert [e["loc"] for e in exc_info.value.errors()] == [(missing,)]


def test_profile_rejects_unknown_language():
    with pytest.raises(ValidationError):
        ProfileCreate.model_validate(valid_profile_payload(preferred_language="fr"))
    with pytest.raises(ValidationError):
        ProfileCreate.model_validate(valid_profile_payload(interface_language="mwr"))


def test_profile_read_converts_orm_times_to_text():
    row = PatientProfile(
        id=3,
        name="Asha Devi",
        age=72,
        weight_kg=Decimal("58.50"),
        preferred_language="hi",
        interface_language="hi",
        instruction_language="mwr",
        allergies=[],
        conditions=["diabetes"],
        wake_time=time(7, 0),
        sleep_time=time(22, 0),
        breakfast_time=time(8, 0),
        lunch_time=time(13, 0),
        dinner_time=time(20, 0),
        is_demo=True,
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )
    read = ProfileRead.model_validate(row)
    assert read.id == 3
    assert read.wake_time == "07:00"
    assert read.dinner_time == "20:00"
    assert read.weight_kg == 58.5
    assert read.ai_consent_at is None


# ---------------------------------------------------------------------------
# Error body
# ---------------------------------------------------------------------------


def test_error_response_matches_the_body_built_by_errors_module():
    fields = [{"field": "age", "message": "This value is not valid."}]
    sent = json.loads(
        error_response(422, ErrorCode.VALIDATION_ERROR, "Please check.", fields).body
    )
    model = ErrorResponse(
        error=ErrorBody(
            code="validation_error",
            message="Please check.",
            fields=[ErrorField(field="age", message="This value is not valid.")],
        )
    )
    assert model.model_dump(mode="json") == sent
    assert ErrorResponse.model_validate(sent) == model


def test_error_response_defaults_match_a_plain_error():
    sent = json.loads(error_response(404, ErrorCode.NOT_FOUND, "Not here.").body)
    parsed = ErrorResponse.model_validate(sent)
    assert parsed.error.fields == []
    assert parsed.error.error_id is None
    assert parsed.model_dump(mode="json") == sent


def test_real_error_responses_parse_as_error_response(tmp_path):
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    app = create_app(settings)

    @app.post("/test/profile")
    def create_profile(body: ProfileCreate):
        return {"ok": True}

    @app.get("/test/boom")
    def boom():
        raise RuntimeError("internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        bad = client.post("/test/profile", json=valid_profile_payload(wake_time="7am"))
        assert bad.status_code == 422
        parsed = ErrorResponse.model_validate(bad.json())
        assert [f.field for f in parsed.error.fields] == ["wake_time"]
        assert parsed.model_dump(mode="json") == bad.json()

        boom = client.get("/test/boom")
        assert boom.status_code == 500
        parsed = ErrorResponse.model_validate(boom.json())
        assert parsed.error.code == "internal_error"
        assert parsed.error.error_id


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


def test_item_requests_reject_unknown_field_names():
    assert ItemCreate(fields={"medicine_name": "Dolo 650"}).fields["medicine_name"] == "Dolo 650"
    with pytest.raises(ValidationError):
        ItemCreate(fields={"colour": "white"})
    assert ItemPatch(edits={"strength": "650 mg"}, confirm=["frequency"]).confirm == ["frequency"]
    with pytest.raises(ValidationError):
        ItemPatch(edits={"colour": "white"})
    with pytest.raises(ValidationError):
        ItemPatch(confirm=["colour"])


def test_apply_requests_accept_only_product_detail_fields():
    assert SuggestionApplyRequest().fields is None
    assert SuggestionApplyRequest(fields=["strength", "dosage_form"]).fields == [
        "strength",
        "dosage_form",
    ]
    with pytest.raises(ValidationError):
        SuggestionApplyRequest(fields=["frequency"])
    with pytest.raises(ValidationError):
        PackScanApplyRequest(fields=["dose_quantity"])
    with pytest.raises(ValidationError):
        PackScanApplyRequest(fields=[])
    request = PackScanApplyRequest(fields=["strength"])
    assert request.confirm_mismatch is False
    assert PackScanApplyRequest(fields=["strength"], confirm_mismatch=True).confirm_mismatch is True


def test_product_details_cannot_carry_regimen_fields():
    ProductDetails(strength="500 mg", ingredients=[{"name": "Paracetamol", "strength": "500 mg"}])
    with pytest.raises(ValidationError):
        ProductDetails.model_validate({"strength": "500 mg", "frequency": "1-0-1"})


def test_dose_status_request_cannot_set_missed():
    assert DoseStatusRequest(status="taken").status == "taken"
    with pytest.raises(ValidationError):
        DoseStatusRequest(status="missed")


# ---------------------------------------------------------------------------
# Schemas built from ORM rows: field names must match the columns
# ---------------------------------------------------------------------------

# (schema, ORM class, schema fields that the service fills in and the ORM row does not have)
ORM_BACKED = [
    (ProfileRead, PatientProfile, set()),
    (PrescriptionRead, Prescription, set()),
    (ItemRead, PrescriptionItem, set()),
    (EnrichmentSuggestionRead, EnrichmentSuggestion, set()),
    (PackScanRead, PackScan, {"name_mismatch"}),
    (MedicineRead, ConfirmedMedicine, set()),
    (MedicineIngredientRead, MedicineIngredient, set()),
    (DoseEventRead, DoseEvent, {"medicine_name", "dose_text", "meal_relation", "missed_guidance_key"}),
    (
        DoseEntryRead,
        DoseEntry,
        {"medicine_name", "strength", "meal_relation", "slot_label", "meal_relation_label"},
    ),
]


@pytest.mark.parametrize("schema, orm, extras", ORM_BACKED, ids=lambda v: getattr(v, "__name__", ""))
def test_schema_fields_exist_on_the_orm_model(schema, orm, extras):
    orm_names = set(inspect(orm).attrs.keys())
    missing = set(schema.model_fields) - orm_names - extras
    assert not missing, f"{schema.__name__} has fields that {orm.__name__} does not: {missing}"


def test_read_schemas_validate_from_orm_rows():
    created = datetime(2026, 1, 1, 8, 0)
    prescription = Prescription(
        id=1,
        profile_id=1,
        source_type="file",
        original_filename="rx.png",
        stored_path="storage/uploads/secret-path.png",
        status="needs_review",
        ocr_pages=[{"text": "Dolo 650", "confidence": 91.5, "source": "ocr"}],
        created_at=created,
    )
    read = PrescriptionRead.model_validate(prescription)
    assert read.ocr_pages[0].text == "Dolo 650"
    assert "stored_path" not in read.model_dump()

    item = PrescriptionItem(
        id=2,
        prescription_id=1,
        fields={"medicine_name": {"value": "Dolo 650", "provenance": "Prescription"}},
        rx_stated={"strength": "650"},
        state="pending",
    )
    item_read = ItemRead.model_validate(item)
    assert item_read.fields["medicine_name"].value == "Dolo 650"

    medicine = ConfirmedMedicine(
        id=4,
        profile_id=1,
        display_name="Dolo 650",
        units_per_dose=Decimal("1.000"),
        pattern=[1, 0, 1],
        duration_ongoing=False,
        active=True,
        start_date=date(2026, 1, 1),
        created_at=created,
        ingredients=[
            MedicineIngredient(
                id=9,
                medicine_id=4,
                name_raw="Paracetamol",
                strength_value=Decimal("650.0000"),
                strength_unit="mg",
                strength_basis="per_unit",
                provenance="Knowledge_Base",
            )
        ],
    )
    medicine_read = MedicineRead.model_validate(medicine)
    assert medicine_read.ingredients[0].strength_value == Decimal("650")
    assert medicine_read.pattern == [1.0, 0.0, 1.0]
    assert json.loads(medicine_read.model_dump_json())["units_per_dose"] == "1.000"

    entry = DoseEntry(
        id=5,
        schedule_id=1,
        medicine_id=4,
        clock_time=time(8, 30),
        slot="after_breakfast",
        basis="meal_rule",
        assumed=False,
    )
    assert DoseEntryRead.model_validate(entry).clock_time == "08:30"

    event = DoseEvent(
        id=6,
        profile_id=1,
        entry_id=5,
        medicine_id=4,
        local_date=date(2026, 1, 1),
        scheduled_time=datetime(2026, 1, 1, 8, 30),
        status="pending",
    )
    assert DoseEventRead.model_validate(event).status == "pending"


# ---------------------------------------------------------------------------
# Every schema must work with FastAPI's OpenAPI generation
# ---------------------------------------------------------------------------


def test_every_schema_builds_a_json_schema():
    count = 0
    for module_info in pkgutil.iter_modules(schemas_package.__path__):
        module = importlib.import_module(f"app.schemas.{module_info.name}")
        for value in vars(module).values():
            if (
                isinstance(value, type)
                and issubclass(value, BaseModel)
                and value.__module__ == module.__name__
            ):
                value.model_json_schema()
                count += 1
    assert count > 40
