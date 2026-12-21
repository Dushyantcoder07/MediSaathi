"""Background processing of an uploaded Prescription: OCR, then structured extraction.

The pipeline is started after upload and retry. It is safe to enqueue more than once: an
atomic status claim lets only one worker process a Prescription.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from sqlalchemy import delete, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.extraction.service import ExtractionFailed, extract_prescription
from app.llm_gateway import (
    LLMAuthError,
    LLMError,
    LLMNotConfigured,
    LLMRateLimited,
    LLMUnavailable,
    get_gateway,
)
from app.models import Prescription, PrescriptionItem
from app.ocr import OcrReadError, OcrUnavailable, get_engine, total_non_whitespace_chars
from app.uploads.service import stored_file_path

logger = logging.getLogger(__name__)

MIN_OCR_CHARS = 10
PROCESSING_BUDGET_SECONDS = 60


def _set_status(session: Session, prescription: Prescription, status: str, detail: str | None = None) -> None:
    prescription.status = status
    prescription.status_detail = detail
    session.commit()


def _claim(session: Session, prescription_id: int) -> bool:
    """Atomically move uploaded -> reading_text. False when another worker has it."""
    result = session.execute(
        update(Prescription)
        .where(Prescription.id == prescription_id, Prescription.status == "uploaded")
        .values(status="reading_text")
    )
    session.commit()
    return result.rowcount == 1


def _ocr_settings(settings: Settings, started: float) -> Settings:
    remaining = max(1.0, PROCESSING_BUDGET_SECONDS - (time.monotonic() - started))
    timeout = max(0.1, min(float(settings.ocr_timeout_seconds), remaining))
    return replace(settings, ocr_timeout_seconds=timeout)


def process_prescription(
    prescription_id: int,
    session_factory: sessionmaker,
    settings: Settings,
) -> None:
    """Run the OCR and extraction pipeline for one Prescription. Never raises."""
    started = time.monotonic()
    with session_factory() as session:
        if not _claim(session, prescription_id):
            return
        prescription = session.get(Prescription, prescription_id)
        if prescription is None:
            return
        try:
            _run(session, prescription, settings, started)
        except Exception as exc:
            # A failure must leave a usable state; details stay out of the response.
            logger.error(
                "Prescription processing failed (id=%s, error=%s)",
                prescription_id,
                type(exc).__name__,
            )
            session.rollback()
            prescription = session.get(Prescription, prescription_id)
            if prescription is not None:
                _set_status(
                    session,
                    prescription,
                    "failed",
                    "Something went wrong while reading this prescription. "
                    "Please retry or enter the medicines by hand.",
                )


def _run(
    session: Session,
    prescription: Prescription,
    settings: Settings,
    started: float,
) -> None:
    path = stored_file_path(prescription.stored_path, settings.upload_dir)
    if path is None:
        _set_status(
            session,
            prescription,
            "failed",
            "The uploaded file could not be found. Please upload it again or enter the medicines by hand.",
        )
        return

    try:
        result = get_engine(_ocr_settings(settings, started)).read(path)
    except OcrUnavailable:
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "Text reading is unavailable on this computer. Please enter the medicines by hand.",
        )
        return
    except OcrReadError:
        _set_status(
            session,
            prescription,
            "failed",
            "This file could not be opened. Please try another file or enter the medicines by hand.",
        )
        return

    prescription.ocr_pages = [
        {"text": page.text, "confidence": page.confidence, "source": page.source}
        for page in result.pages
    ]
    session.commit()

    if total_non_whitespace_chars(result) < MIN_OCR_CHARS:
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "Not enough text could be read from this file. Please enter the medicines by hand.",
        )
        return
    if time.monotonic() - started > PROCESSING_BUDGET_SECONDS:
        _set_status(
            session,
            prescription,
            "failed",
            "Reading this prescription took too long. Please retry or enter the medicines by hand.",
        )
        return

    prescription.status = "extracting"
    session.commit()
    ocr_text = "\n".join(page.text for page in result.pages)
    remaining = max(1.0, PROCESSING_BUDGET_SECONDS - (time.monotonic() - started))
    gateway = get_gateway(settings)
    try:
        items = extract_prescription(
            ocr_text, gateway, settings, timeout_s=min(remaining, settings.llm_timeout_seconds)
        )
    except LLMNotConfigured:
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "AI extraction is not set up. The text was kept; please enter the medicines by hand.",
        )
        return
    except LLMAuthError:
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "The AI key was rejected. The text was kept; please check the settings or enter the medicines by hand.",
        )
        return
    except LLMRateLimited:
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "The AI service is busy. The text was kept; please try again or enter the medicines by hand.",
        )
        return
    except (LLMUnavailable, LLMError):
        _set_status(
            session,
            prescription,
            "needs_manual_entry",
            "AI extraction is unavailable. The text was kept; please enter the medicines by hand.",
        )
        return
    except ExtractionFailed:
        _set_status(
            session,
            prescription,
            "failed",
            "The AI answer could not be read. Please retry or enter the medicines by hand.",
        )
        return

    if time.monotonic() - started > PROCESSING_BUDGET_SECONDS:
        _set_status(
            session,
            prescription,
            "failed",
            "Reading this prescription took too long. Please retry or enter the medicines by hand.",
        )
        return

    session.execute(
        delete(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription.id)
    )
    for fields in items:
        rx_stated = {
            name: fields[name].value
            for name in ("strength", "active_ingredient")
            if fields[name].value
        }
        session.add(
            PrescriptionItem(
                prescription_id=prescription.id,
                fields={
                    name: value.model_dump(mode="json") for name, value in fields.items()
                },
                rx_stated=rx_stated,
                state="pending",
            )
        )
    _set_status(session, prescription, "needs_review")
    logger.info("Prescription %s is ready for review", prescription.id)