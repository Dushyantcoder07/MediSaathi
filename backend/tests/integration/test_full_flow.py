"""End-to-end backend flow with fake LLM and search providers.

Covers demo loading, upload to review, enrichment, acceptance, safety analysis, schedule
acceptance, dose tracking, recomputation on profile change, error mapping, and CORS.
No real OCR program, network, or API key is needed: the PDFs carry a text layer and the
providers are registered fakes.
"""

import json
from datetime import datetime, timedelta

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm_gateway import LLMProvider, LLMResponse, ProviderCapabilities, registry
from app.main import create_app
from app.models import DoseEvent
from app.search_gateway import registry as search_registry
from app.search_gateway.base import SearchProvider
from app.search_gateway.types import SearchHit

ORIGIN = "http://localhost:5173"


def make_pdf(text: str) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    return document.tobytes()


class FakeLLM(LLMProvider):
    name = "fake"
    model = "fake-model"
    capabilities = ProviderCapabilities(json_schema=True, json_object=True)

    def is_configured(self) -> bool:
        return True

    def complete(self, request, json_mode) -> LLMResponse:
        text = request.user
        if request.purpose == "extraction":
            if "Tylenol" in text:
                name = "Tylenol Extra Strength"
            else:
                name = "Panadol"
            payload = {
                "items": [
                    {
                        "medicine_name": {
                            "value": name,
                            "source_text": name,
                            "confidence": 0.95,
                        },
                        "strength": {
                            "value": "500 mg",
                            "source_text": "500 mg",
                            "confidence": 0.9,
                        },
                        "dose_quantity": {
                            "value": "1 tablet",
                            "source_text": "1 tablet",
                            "confidence": 0.9,
                        },
                        "frequency": {
                            "value": "twice daily",
                            "source_text": "twice daily",
                            "confidence": 0.9,
                        },
                        "meal_relation_text": {
                            "value": "after food",
                            "source_text": "after food",
                            "confidence": 0.9,
                        },
                        "duration": {
                            "value": "5 days",
                            "source_text": "5 days",
                            "confidence": 0.9,
                        },
                    }
                ]
            }
        elif request.purpose in {"web_details", "pack_extraction"}:
            payload = {
                "brand_name": {"value": "Panadol", "source_text": "Panadol", "confidence": 0.9},
                "manufacturer": {"value": "Haleon", "source_text": "Haleon", "confidence": 0.9},
                "strength": {"value": "500 mg", "source_text": "500 mg", "confidence": 0.9},
                "dosage_form": {"value": "tablet", "source_text": "tablet", "confidence": 0.9},
                "ingredients": [
                    {
                        "name": "paracetamol",
                        "strength": "500 mg",
                        "source_text": "paracetamol 500 mg",
                        "confidence": 0.9,
                    }
                ],
            }
        else:
            payload = {"translation": "Take as directed"}
        return LLMResponse(text=json.dumps(payload), model=self.model)


class FakeSearch(SearchProvider):
    name = "fake_search"

    def is_configured(self) -> bool:
        return True

    def search(self, request) -> list[SearchHit]:
        return [
            SearchHit(
                url="https://www.nhs.uk/medicines/panadol",
                title="Panadol",
                text="Panadol paracetamol 500 mg tablet Haleon",
            ),
            # An untrusted hit must be dropped by the trusted-domain filter.
            SearchHit(
                url="https://untrusted.example/panadol",
                title="Other",
                text="Panadol paracetamol 500 mg tablet Haleon",
            ),
        ]


@pytest.fixture
def fake_providers():
    provider = FakeLLM()
    registry.register("fake", lambda settings: provider, replace=True)
    search = FakeSearch()
    search_registry.register("fake_search", lambda settings: search)
    yield
    registry.unregister("fake")
    search_registry.unregister("fake_search")


@pytest.fixture
def client(tmp_path, fake_providers):
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        upload_dir=str(tmp_path / "uploads"),
        cors_origins=(ORIGIN,),
        llm_provider="fake",
        llm_model="fake-model",
        web_lookup_enabled=True,
        search_provider="fake_search",
        search_api_key="test-key",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def make_profile(client, **overrides):
    payload = {
        "name": "Asha Devi",
        "age": 72,
        "preferred_language": "en",
        "allergies": ["Penicillin"],
        "conditions": [],
        "wake_time": "07:00",
        "breakfast_time": "08:00",
        "lunch_time": "13:00",
        "dinner_time": "20:00",
        "sleep_time": "22:00",
    }
    payload.update(overrides)
    response = client.post("/api/v1/profiles", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def accept_item(client, item):
    uncertain = [
        name
        for name, field in item["fields"].items()
        if field["uncertain"] and not field["confirmed"]
    ]
    if uncertain:
        response = client.patch(f"/api/v1/items/{item['id']}", json={"confirm": uncertain})
        assert response.status_code == 200, response.text
    response = client.post(f"/api/v1/items/{item['id']}/accept")
    assert response.status_code == 200, response.text
    return response.json()


def test_upload_review_enrich_accept_safety_schedule_and_doses(client):
    profile = make_profile(client)
    pid = profile["id"]

    # Upload two prescriptions from different doctors.
    files = [
        ("files", ("panadol.pdf", make_pdf("Panadol 500 mg 1 tablet twice daily after food 5 days"), "application/pdf")),
        ("files", ("tylenol.pdf", make_pdf("Tylenol Extra Strength 500 mg 1 tablet twice daily after food 5 days"), "application/pdf")),
    ]
    response = client.post(f"/api/v1/profiles/{pid}/prescriptions", files=files)
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert all(item["status"] == "accepted" for item in results), results

    medicine_ids = []
    for result in results:
        prescription = client.get(f"/api/v1/prescriptions/{result['prescription_id']}").json()
        assert prescription["status"] == "needs_review", prescription
        items = client.get(f"/api/v1/prescriptions/{prescription['id']}/items").json()
        assert len(items) == 1
        item = items[0]
        assert item["fields"]["medicine_name"]["value"] in {"Panadol", "Tylenol Extra Strength"}

        # Knowledge-base enrichment fills the missing product details.
        suggestions = client.post(f"/api/v1/items/{item['id']}/lookup").json()["suggestions"]
        assert suggestions, "knowledge base should have a suggestion"
        applied = client.post(
            f"/api/v1/items/{item['id']}/suggestions/{suggestions[0]['id']}/apply",
            json={"fields": ["strength", "active_ingredient", "dosage_form"]},
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["fields"]["frequency"]["value"] == "twice daily"
        medicine = accept_item(client, applied.json())
        medicine_ids.append(medicine["id"])

    # Two brands sharing paracetamol produce a duplicate-ingredient finding.
    safety = client.get(f"/api/v1/profiles/{pid}/safety").json()
    assert safety["status"] == "checked"
    assert any(f["type"] == "duplicate_ingredient" for f in safety["findings"])
    assert safety["dataset_label"].endswith("demonstration data")

    # Propose and accept a schedule, then track a dose.
    schedule = client.post(f"/api/v1/profiles/{pid}/schedule/propose").json()
    assert schedule["status"] == "proposed"
    assert schedule["entries"]
    accepted = client.post(f"/api/v1/schedule/{schedule['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"

    dashboard = client.get(f"/api/v1/profiles/{pid}/dashboard").json()
    assert dashboard["active_medicine_count"] == 2
    events = dashboard["today_events"] + dashboard["upcoming_events"]
    assert events, "accepted schedule should create dose events"
    event = events[0]
    # Move the event into the Grace_Window so the status change is allowed.
    with client.app.state.session_factory() as session:
        row = session.get(DoseEvent, event["id"])
        row.scheduled_time = datetime.now() - timedelta(minutes=10)
        session.commit()
    marked = client.post(f"/api/v1/doses/{event['id']}/status", json={"status": "taken"})
    assert marked.status_code == 200, marked.text
    assert marked.json()["status"] == "taken"

    # A routine change recomputes safety and marks the accepted schedule Outdated.
    updated = client.put(
        f"/api/v1/profiles/{pid}",
        json={
            "name": profile["name"],
            "age": profile["age"],
            "preferred_language": "en",
            "allergies": ["Penicillin"],
            "conditions": [],
            "wake_time": "06:30",
            "breakfast_time": "08:00",
            "lunch_time": "13:00",
            "dinner_time": "20:00",
            "sleep_time": "22:00",
        },
    )
    assert updated.status_code == 200, updated.text
    current = client.get(f"/api/v1/profiles/{pid}/schedule").json()
    assert current["status"] == "outdated"
    assert client.get(f"/api/v1/profiles/{pid}/safety").status_code == 200

    # Deactivating a medicine removes it from the next safety run.
    deactivated = client.patch(f"/api/v1/medicines/{medicine_ids[0]}", json={"active": False})
    assert deactivated.status_code == 200
    safety = client.get(f"/api/v1/profiles/{pid}/safety").json()
    assert all(medicine_ids[0] not in f["medicine_ids"] for f in safety["findings"])


def test_demo_load_safety_scenarios_and_sample_preview(client):
    response = client.post("/api/v1/demo/load?accept=true")
    assert response.status_code == 201, response.text
    body = response.json()
    pid = body["profile_id"]
    assert body["accepted_medicine_ids"]
    assert body["schedule_id"]

    safety = client.get(f"/api/v1/profiles/{pid}/safety").json()
    types = {finding["type"] for finding in safety["findings"]}
    assert {"duplicate_ingredient", "interaction", "monitoring", "condition_caution"} <= types

    schedule = client.get(f"/api/v1/profiles/{pid}/schedule").json()
    assert any(conflict["type"] == "separation_rule" for conflict in schedule["conflicts"])

    preview = client.get(f"/api/v1/prescriptions/{body['prescription_ids'][0]}/pages/1.png")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"


def test_web_lookup_consent_domain_filter_and_regimen_isolation(client):
    profile = make_profile(client)
    pid = profile["id"]
    manual = client.post(
        f"/api/v1/profiles/{pid}/prescriptions/manual",
        json={"items": [{"fields": {"medicine_name": "Panadol", "frequency": "twice daily"}}]},
    ).json()
    item = client.get(f"/api/v1/prescriptions/{manual['id']}/items").json()[0]

    # Consent is required before the search provider is called.
    blocked = client.post(f"/api/v1/items/{item['id']}/lookup/web")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "consent_required"

    assert client.post(f"/api/v1/profiles/{pid}/consents", json={"kind": "web"}).status_code == 200
    response = client.post(f"/api/v1/items/{item['id']}/lookup/web")
    assert response.status_code == 200, response.text
    suggestions = response.json()["suggestions"]
    assert len(suggestions) == 1
    assert suggestions[0]["source_url"] == "https://www.nhs.uk/medicines/panadol"
    assert suggestions[0]["source_tier"] == "official"

    applied = client.post(
        f"/api/v1/items/{item['id']}/suggestions/{suggestions[0]['id']}/apply",
        json={"fields": ["strength", "active_ingredient", "dosage_form"]},
    )
    assert applied.status_code == 200, applied.text
    fields = applied.json()["fields"]
    assert fields["strength"]["provenance"] == "Web_Lookup"
    assert fields["active_ingredient"]["value"] == "paracetamol 500 mg"
    # Enrichment never supplies regimen details.
    assert fields["frequency"]["value"] == "twice daily"
    assert fields["dose_quantity"]["value"] is None


def test_error_mapping_and_cors(client):
    missing = client.get("/api/v1/profiles/999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    invalid = client.post("/api/v1/profiles", json={"name": "A"})
    assert invalid.status_code == 422
    error = invalid.json()["error"]
    assert error["code"] == "validation_error"
    assert error["fields"]

    allowed = client.options(
        "/api/v1/health",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN

    blocked = client.get("/api/v1/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers