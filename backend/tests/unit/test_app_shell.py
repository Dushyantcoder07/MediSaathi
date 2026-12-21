"""Tests for the application shell: startup, error shape, CORS, settings, and log redaction."""

import io
import logging
import re
from dataclasses import fields
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import Settings
from app.errors import AppError, ErrorCode
from app.logging_config import RedactingFilter
from app.main import create_app

ORIGIN = "http://localhost:5173"
ERROR_KEYS = {"code", "message", "fields", "error_id"}


class Body(BaseModel):
    age: int


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        cors_origins=(ORIGIN,),
    )
    app = create_app(settings)

    @app.post("/test/validate")
    def validate(body: Body):
        return {"age": body.age}

    @app.get("/test/boom")
    def boom():
        raise RuntimeError("internal detail that must not leak")

    @app.get("/test/missing-profile")
    def missing_profile():
        raise AppError(ErrorCode.NOT_FOUND, "Profile not found.", 404)

    with TestClient(app) as test_client:
        yield test_client


def test_app_starts_and_serves_openapi(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "MediSaathi API"
    assert client.get("/docs").status_code == 200


def test_unknown_url_returns_not_found_error_shape(client):
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == ERROR_KEYS
    assert error["code"] == "not_found"
    assert error["fields"] == []
    assert error["error_id"] is None


def test_app_error_uses_its_status_and_code(client):
    response = client.get("/test/missing-profile")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "Profile not found."


def test_validation_failure_returns_4xx_without_internals(client):
    response = client.post("/test/validate", json={"age": "not-a-number"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert set(error) == ERROR_KEYS
    assert error["code"] == "validation_error"
    assert [f["field"] for f in error["fields"]] == ["age"]
    text = response.text.lower()
    for leaked in ("not-a-number", "input", "pydantic", "ctx", "traceback"):
        assert leaked not in text

    missing = client.post("/test/validate", json={})
    assert missing.json()["error"]["fields"] == [
        {"field": "age", "message": "This field is required."}
    ]


def test_unexpected_exception_returns_500_with_error_id(client, caplog):
    response = client.get("/test/boom")
    assert response.status_code == 500
    error = response.json()["error"]
    assert set(error) == ERROR_KEYS
    assert error["code"] == "internal_error"
    assert error["error_id"]
    assert "internal detail" not in response.text
    assert "RuntimeError" not in response.text
    assert error["error_id"] in caplog.text  # details are logged, keyed by the error ID


def test_cors_allows_only_the_configured_origin(client):
    allowed = client.options(
        "/test/validate", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN

    other = "http://evil.example"
    blocked = client.options(
        "/test/validate", headers={"Origin": other, "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in blocked.headers
    simple = client.get("/openapi.json", headers={"Origin": other})
    assert "access-control-allow-origin" not in simple.headers

    # Error responses can be read by the frontend, so they carry the CORS header as well.
    error = client.get("/test/boom", headers={"Origin": ORIGIN})
    assert error.status_code == 500
    assert error.headers["access-control-allow-origin"] == ORIGIN


def test_redacting_filter_removes_secret_name_ocr_text_and_file_name():
    secret = "sk-test-1234567890"
    name = "Ramesh Kumar"
    ocr_text = "Tab Dolo 650 mg\n1-0-1 after food"
    file_name = "rx_scan_ramesh.jpg"
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactingFilter([secret, name, ocr_text, file_name]))
    logger = logging.getLogger("test.redaction")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        logger.info("calling provider with key %s", secret)
        logger.info("profile created for %s", name.upper())  # matching ignores case
        logger.info("text read: " + ocr_text)
        logger.info("stored upload %s", file_name)
        logger.info("prescription 42 finished in 3 ms")
        try:
            raise ValueError(f"cannot parse prescription of {name}")
        except ValueError:
            logger.exception("processing failed")
    finally:
        logger.removeHandler(handler)

    output = stream.getvalue()
    for value in (secret, name, name.upper(), ocr_text, file_name):
        assert value not in output
    assert output.count("[redacted]") >= 5
    assert "prescription 42 finished in 3 ms" in output  # other text is untouched


def test_settings_read_environment_and_match_env_example(monkeypatch):
    monkeypatch.setattr("app.config.load_dotenv", lambda: None)  # ignore a developer's .env
    for f in fields(Settings):
        monkeypatch.delenv(f.name.upper(), raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-secret-value")
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    monkeypatch.setenv("WEB_LOOKUP_ENABLED", "true")
    monkeypatch.setenv("CORS_ORIGINS", "http://a.example, http://b.example")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "")  # empty keeps the default
    settings = Settings.from_env()
    assert settings.llm_provider == "groq"
    assert settings.max_upload_mb == 5
    assert settings.web_lookup_enabled is True
    assert settings.cors_origins == ("http://a.example", "http://b.example")
    assert settings.llm_timeout_seconds == 60
    assert settings.secret_values() == ["gsk-secret-value"]
    assert "gsk-secret-value" not in repr(settings)

    monkeypatch.setenv("MAX_UPLOAD_MB", "ten")
    with pytest.raises(ValueError, match="MAX_UPLOAD_MB"):
        Settings.from_env()

    example = Path(__file__).resolve().parents[2] / ".env.example"
    listed = set(re.findall(r"^([A-Z_]+)=", example.read_text(), flags=re.MULTILINE))
    assert listed == {f.name.upper() for f in fields(Settings)}
