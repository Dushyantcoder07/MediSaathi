"""Demonstration dataset seed models and the knowledge base loader.

The seed files live in ``app/data/kb`` and are plain JSON, separate from application code
(Requirement 6.7). Every record and rule must carry a ``source`` citation and a
``review_status``. A record that fails validation is skipped and logged by ID only, so one
bad record never stops the rest from loading (Requirement 6.9).

Loading is idempotent: startup calls :func:`seed_knowledge_base`, which does nothing when the
knowledge base already contains data. ``python -m app.knowledge.seed --reload`` replaces the
stored data after the files change.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import init_db, make_engine, make_session_factory
from app.models import (
    KbConditionRule,
    KbDataset,
    KbDoseLimitRule,
    KbIngredient,
    KbInteractionRule,
    KbMedicine,
    KbMedicineIngredient,
    KbMonitoringRule,
    KbSeparationRule,
)

logger = logging.getLogger(__name__)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "kb"
REVIEW_STATUSES = ("demonstration_unreviewed", "reviewed")

ReviewStatus = Literal["demonstration_unreviewed", "reviewed"]
RuleKind = Literal["ingredient", "class"]
RuleSeverity = Literal["information", "caution", "high"]
StrengthBasis = Literal["per_unit", "per_ml"]


class SeedRecord(BaseModel):
    """Fields every seeded record and rule must have."""

    model_config = ConfigDict(extra="ignore")

    # Required with no default: a record without a source or review status is invalid
    # and is skipped by the loader (Requirements 6.3 and 6.9).
    source: str
    review_status: ReviewStatus

    @field_validator("source")
    @classmethod
    def _require_source(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("a source citation is required")
        return value.strip()

    @field_validator("review_status", mode="before")
    @classmethod
    def _require_review_status(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError("a review status is required")
        return value


class SeedDataset(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    version: str
    is_demonstration: bool = True
    label: str | None = None

    @field_validator("name", "version")
    @classmethod
    def _require_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("dataset name and version are required")
        return value.strip()


class SeedIngredient(SeedRecord):
    id: str
    canonical_name: str
    synonyms: list[str] = []
    classes: list[str] = []
    narrow_window: bool = False

    @field_validator("id", "canonical_name")
    @classmethod
    def _require_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("ingredient id and name are required")
        return value.strip()


class SeedMedicineIngredient(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ingredient_id: str
    strength_value: Decimal | None = None
    strength_unit: str | None = None
    strength_basis: StrengthBasis | None = None

    @field_validator("ingredient_id")
    @classmethod
    def _require_ingredient(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("ingredient id is required")
        return value.strip()


class SeedMedicine(SeedRecord):
    id: int | None = None
    brand_name: str
    manufacturer: str | None = None
    generic_name: str | None = None
    dosage_form: str | None = None
    therapeutic_class: str | None = None
    indication_text: str | None = None
    indication_source: str | None = None
    warnings: list[str] = []
    ingredients: list[SeedMedicineIngredient] = []

    @field_validator("brand_name")
    @classmethod
    def _require_brand(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("brand name is required")
        return value.strip()

    @model_validator(mode="after")
    def _indication_needs_source(self) -> SeedMedicine:
        # Requirement 6.5: indication text is optional, but it must be sourced.
        if self.indication_text and not (self.indication_source or "").strip():
            raise ValueError("indication text needs an indication source")
        return self


class SeedInteractionRule(SeedRecord):
    id: str
    a_kind: RuleKind
    a_ref: str
    b_kind: RuleKind
    b_ref: str
    severity: RuleSeverity
    source_severity_label: str | None = None
    explanation_en: str
    explanation_hi: str | None = None


class SeedDoseLimitRule(SeedRecord):
    id: str
    ingredient_id: str
    age_min: int | None = None
    age_max: int | None = None
    max_daily_amount: Decimal
    unit: str
    note: str | None = None

    @model_validator(mode="after")
    def _valid_band(self) -> SeedDoseLimitRule:
        if self.age_min is not None and self.age_min < 0:
            raise ValueError("age_min must not be negative")
        if self.age_max is not None and self.age_max < 0:
            raise ValueError("age_max must not be negative")
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValueError("age_min must not be greater than age_max")
        if self.max_daily_amount <= 0:
            raise ValueError("max_daily_amount must be positive")
        if not self.unit.strip():
            raise ValueError("unit is required")
        return self


class SeedMonitoringRule(SeedRecord):
    id: str
    ingredient_id: str
    guidance_en: str
    guidance_hi: str | None = None
    keywords: list[str] = []


class SeedConditionRule(SeedRecord):
    id: str
    a_kind: RuleKind
    a_ref: str
    condition_terms: list[str] = []
    severity: RuleSeverity
    explanation_en: str
    explanation_hi: str | None = None


class SeedSeparationRule(SeedRecord):
    id: str
    a_ref: str
    b_ref: str
    min_gap_minutes: int
    explanation_en: str

    @field_validator("min_gap_minutes")
    @classmethod
    def _positive_gap(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("min_gap_minutes must be positive")
        return value


@dataclass(frozen=True)
class SeedReport:
    """What happened during a load. ``loaded`` is False when data was already present."""

    loaded: bool
    dataset_label: str | None = None
    skipped: tuple[str, ...] = field(default_factory=tuple)


def dataset_label(name: str, version: str, is_demonstration: bool) -> str:
    label = f"{name} v{version}"
    return f"{label} – demonstration data" if is_demonstration else label


def knowledge_base_loaded(session: Session) -> bool:
    """True when a dataset row or any ingredient already exists."""
    has_dataset = session.execute(select(func.count()).select_from(KbDataset)).scalar_one()
    if has_dataset:
        return True
    return bool(session.execute(select(func.count()).select_from(KbIngredient)).scalar_one())


def _read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.warning("Knowledge base file is missing: %s", path.name)
    except (OSError, ValueError):
        # Never log file contents: a seed file may be malformed, not secret, but IDs only.
        logger.warning("Knowledge base file could not be read: %s", path.name)
    return None


def _records(path: Path) -> list[object]:
    data = _read_json(path)
    if data is None:
        return []
    if not isinstance(data, list):
        logger.warning("Knowledge base file must contain a list: %s", path.name)
        return []
    return data


def _record_id(raw: object, index: int) -> str:
    if isinstance(raw, dict) and raw.get("id") not in (None, ""):
        return str(raw["id"])
    return f"#{index + 1}"


def _duplicate(
    session: Session, model: type, record_id: str, kind: str, skipped: list[str]
) -> bool:
    """True when a rule ID is already stored (or was added earlier in this load)."""
    # session.get autoflushes pending rows, so earlier records in this load are seen too.
    if session.get(model, record_id) is None:
        return False
    skipped.append(f"{kind}:{record_id}")
    logger.warning("Skipped duplicate knowledge base %s record %s", kind, record_id)
    return True


def _validate(model: type[BaseModel], raw: object, kind: str, index: int, skipped: list[str]):
    try:
        return model.model_validate(raw)
    except ValueError:
        record_id = _record_id(raw, index)
        skipped.append(f"{kind}:{record_id}")
        # Requirement 6.9: report the record ID only, never the record body.
        logger.warning("Skipped invalid knowledge base %s record %s", kind, record_id)
        return None


def _clear_tables(session: Session) -> None:
    # Children first. ConfirmedMedicine.kb_medicine_id has no foreign key, so a reload
    # does not break confirmed medicines; the resolver re-links them later.
    for model in (
        KbMedicineIngredient,
        KbInteractionRule,
        KbDoseLimitRule,
        KbMonitoringRule,
        KbConditionRule,
        KbSeparationRule,
        KbMedicine,
        KbIngredient,
        KbDataset,
    ):
        session.execute(delete(model))


def load_knowledge_base(
    session: Session,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    *,
    replace: bool = False,
) -> SeedReport:
    """Load the demonstration dataset into empty knowledge tables.

    When ``replace`` is True the existing rows are removed first. Invalid records are
    skipped. The function commits once; a database error rolls the whole load back.
    """
    data_dir = Path(data_dir)
    if not replace and knowledge_base_loaded(session):
        existing = session.execute(select(KbDataset)).scalars().first()
        return SeedReport(False, existing.label if existing else None)

    skipped: list[str] = []
    if replace:
        _clear_tables(session)

    dataset_raw = _read_json(data_dir / "dataset.json")
    dataset = _validate(SeedDataset, dataset_raw, "dataset", 0, skipped) if dataset_raw else None
    label: str | None = None
    if dataset is not None:
        label = (
            dataset.label.strip()
            if dataset.label and dataset.label.strip()
            else dataset_label(dataset.name, dataset.version, dataset.is_demonstration)
        )
        session.add(
            KbDataset(
                name=dataset.name,
                version=dataset.version,
                label=label,
                is_demonstration=dataset.is_demonstration,
            )
        )
    elif dataset_raw is not None:
        skipped.append("dataset")

    ingredients: dict[str, KbIngredient] = {}
    for index, raw in enumerate(_records(data_dir / "ingredients.json")):
        record = _validate(SeedIngredient, raw, "ingredient", index, skipped)
        if record is None:
            continue
        if record.id in ingredients:
            skipped.append(f"ingredient:{record.id}")
            logger.warning("Skipped duplicate knowledge base ingredient record %s", record.id)
            continue
        ingredients[record.id] = KbIngredient(
            id=record.id,
            canonical_name=record.canonical_name,
            synonyms=list(record.synonyms),
            classes=list(record.classes),
            narrow_window=record.narrow_window,
            source=record.source,
            review_status=record.review_status,
        )
    session.add_all(ingredients.values())
    session.flush()

    classes = {c for ingredient in ingredients.values() for c in ingredient.classes}

    def _ref_exists(kind: str, ref: str) -> bool:
        return ref in ingredients if kind == "ingredient" else ref in classes

    medicines: set[int] = set()
    for index, raw in enumerate(_records(data_dir / "medicines.json")):
        record = _validate(SeedMedicine, raw, "medicine", index, skipped)
        if record is None:
            continue
        if record.id is not None:
            if record.id in medicines or session.get(KbMedicine, record.id) is not None:
                skipped.append(f"medicine:{record.id}")
                logger.warning("Skipped duplicate knowledge base medicine record %s", record.id)
                continue
            medicines.add(record.id)
        medicine = KbMedicine(
            id=record.id,
            brand_name=record.brand_name,
            manufacturer=record.manufacturer,
            generic_name=record.generic_name,
            dosage_form=record.dosage_form,
            therapeutic_class=record.therapeutic_class,
            indication_text=record.indication_text,
            indication_source=record.indication_source,
            warnings=list(record.warnings),
            source=record.source,
            review_status=record.review_status,
        )
        session.add(medicine)
        session.flush()  # assigns the id when the file does not provide one
        seen_links: set[str] = set()
        for link in record.ingredients:
            if link.ingredient_id not in ingredients:
                skipped.append(f"medicine:{medicine.id}")
                logger.warning(
                    "Skipped unknown ingredient reference in medicine record %s", medicine.id
                )
                continue
            if link.ingredient_id in seen_links:
                continue
            seen_links.add(link.ingredient_id)
            session.add(
                KbMedicineIngredient(
                    medicine_id=medicine.id,
                    ingredient_id=link.ingredient_id,
                    strength_value=link.strength_value,
                    strength_unit=link.strength_unit,
                    strength_basis=link.strength_basis,
                )
            )

    for index, raw in enumerate(_records(data_dir / "interactions.json")):
        record = _validate(SeedInteractionRule, raw, "interaction rule", index, skipped)
        if record is None:
            continue
        if not _ref_exists(record.a_kind, record.a_ref) or not _ref_exists(
            record.b_kind, record.b_ref
        ):
            skipped.append(f"interaction:{record.id}")
            logger.warning("Skipped interaction rule %s with an unknown reference", record.id)
            continue
        if _duplicate(session, KbInteractionRule, record.id, "interaction", skipped):
            continue
        session.add(
            KbInteractionRule(
                id=record.id,
                a_kind=record.a_kind,
                a_ref=record.a_ref,
                b_kind=record.b_kind,
                b_ref=record.b_ref,
                severity=record.severity,
                source_severity_label=record.source_severity_label,
                explanation_en=record.explanation_en,
                explanation_hi=record.explanation_hi,
                source=record.source,
                review_status=record.review_status,
            )
        )

    for index, raw in enumerate(_records(data_dir / "dose_limits.json")):
        record = _validate(SeedDoseLimitRule, raw, "dose limit", index, skipped)
        if record is None:
            continue
        if record.ingredient_id not in ingredients:
            skipped.append(f"dose-limit:{record.id}")
            logger.warning("Skipped dose limit rule %s with an unknown ingredient", record.id)
            continue
        if _duplicate(session, KbDoseLimitRule, record.id, "dose-limit", skipped):
            continue
        session.add(
            KbDoseLimitRule(
                id=record.id,
                ingredient_id=record.ingredient_id,
                age_min=record.age_min,
                age_max=record.age_max,
                max_daily_amount=record.max_daily_amount,
                unit=record.unit,
                note=record.note,
                source=record.source,
                review_status=record.review_status,
            )
        )

    for index, raw in enumerate(_records(data_dir / "monitoring.json")):
        record = _validate(SeedMonitoringRule, raw, "monitoring rule", index, skipped)
        if record is None:
            continue
        if record.ingredient_id not in ingredients:
            skipped.append(f"monitoring:{record.id}")
            logger.warning("Skipped monitoring rule %s with an unknown ingredient", record.id)
            continue
        if _duplicate(session, KbMonitoringRule, record.id, "monitoring", skipped):
            continue
        session.add(
            KbMonitoringRule(
                id=record.id,
                ingredient_id=record.ingredient_id,
                guidance_en=record.guidance_en,
                guidance_hi=record.guidance_hi,
                keywords=list(record.keywords),
                source=record.source,
                review_status=record.review_status,
            )
        )

    for index, raw in enumerate(_records(data_dir / "condition_cautions.json")):
        record = _validate(SeedConditionRule, raw, "condition caution", index, skipped)
        if record is None:
            continue
        if not _ref_exists(record.a_kind, record.a_ref):
            skipped.append(f"condition:{record.id}")
            logger.warning("Skipped condition rule %s with an unknown reference", record.id)
            continue
        if _duplicate(session, KbConditionRule, record.id, "condition", skipped):
            continue
        session.add(
            KbConditionRule(
                id=record.id,
                a_kind=record.a_kind,
                a_ref=record.a_ref,
                condition_terms=list(record.condition_terms),
                severity=record.severity,
                explanation_en=record.explanation_en,
                explanation_hi=record.explanation_hi,
                source=record.source,
                review_status=record.review_status,
            )
        )

    for index, raw in enumerate(_records(data_dir / "separations.json")):
        record = _validate(SeedSeparationRule, raw, "separation rule", index, skipped)
        if record is None:
            continue
        if record.a_ref not in ingredients or record.b_ref not in ingredients:
            skipped.append(f"separation:{record.id}")
            logger.warning("Skipped separation rule %s with an unknown ingredient", record.id)
            continue
        if _duplicate(session, KbSeparationRule, record.id, "separation", skipped):
            continue
        session.add(
            KbSeparationRule(
                id=record.id,
                a_ref=record.a_ref,
                b_ref=record.b_ref,
                min_gap_minutes=record.min_gap_minutes,
                explanation_en=record.explanation_en,
                source=record.source,
                review_status=record.review_status,
            )
        )

    session.commit()
    logger.info(
        "Knowledge base loaded: %s (%d ingredients, %d skipped records)",
        label or "no dataset label",
        len(ingredients),
        len(skipped),
    )
    return SeedReport(True, label, tuple(skipped))


def seed_knowledge_base(
    session: Session, data_dir: Path | str = DEFAULT_DATA_DIR
) -> SeedReport:
    """Startup entry point: load only when the knowledge tables are empty."""
    return load_knowledge_base(session, data_dir, replace=False)


def main(argv: list[str] | None = None) -> int:
    """Management command: ``python -m app.knowledge.seed [--reload] [--data-dir PATH]``."""
    parser = argparse.ArgumentParser(description="Load the MediSaathi demonstration dataset")
    parser.add_argument(
        "--reload", action="store_true", help="replace the stored knowledge base"
    )
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="seed file folder")
    args = parser.parse_args(argv)

    from app.config import Settings

    data_dir = Path(args.data_dir)
    if not data_dir.is_dir():
        parser.error(f"Seed folder does not exist: {data_dir}")
    if args.reload and not (data_dir / "dataset.json").is_file():
        parser.error("Refusing to replace the knowledge base: dataset.json is missing")

    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as session:
        report = load_knowledge_base(session, data_dir, replace=args.reload)
    engine.dispose()
    if not report.loaded:
        print("Knowledge base already loaded; use --reload to replace it.")
    else:
        print(f"Knowledge base loaded: {report.dataset_label}")
        if report.skipped:
            print(f"Skipped {len(report.skipped)} invalid records: {', '.join(report.skipped)}")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised as a command
    raise SystemExit(main())