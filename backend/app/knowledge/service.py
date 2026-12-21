"""Read access to the Medicine Knowledge Base.

The loader lives in :mod:`app.knowledge.seed`; this module is the small query surface used by
API routes and later by the resolver, lookup, and safety services.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.knowledge.types import (
    ConditionRule,
    DoseLimitRule,
    IngredientInfo,
    InteractionRule,
    KnowledgeSnapshot,
    MonitoringRule,
    RuleRef,
    SeparationRule,
)
from app.models import (
    KbConditionRule,
    KbDataset,
    KbDoseLimitRule,
    KbIngredient,
    KbInteractionRule,
    KbMedicine,
    KbMonitoringRule,
    KbSeparationRule,
)


def get_dataset(session: Session) -> KbDataset | None:
    return session.execute(select(KbDataset).order_by(KbDataset.id)).scalars().first()


def get_dataset_label(session: Session) -> str:
    """The Dataset_Label shown with findings. Empty when no dataset is loaded."""
    dataset = get_dataset(session)
    return dataset.label if dataset else ""


def get_medicine(session: Session, medicine_id: int) -> KbMedicine | None:
    return session.get(KbMedicine, medicine_id)


def search_medicines(session: Session, query: str, limit: int = 10) -> list[KbMedicine]:
    """Autocomplete search by brand or generic name (Requirement 6.10 / 28.4)."""
    text = (query or "").strip()
    if not text:
        return []
    pattern = f"%{text}%"
    statement = (
        select(KbMedicine)
        .options(selectinload(KbMedicine.ingredients))
        .where(
            or_(
                KbMedicine.brand_name.ilike(pattern),
                KbMedicine.generic_name.ilike(pattern),
            )
        )
        .order_by(KbMedicine.brand_name, KbMedicine.id)
        .limit(limit)
    )
    return list(session.execute(statement).scalars())


def ingredient_names(session: Session, ingredient_ids: set[str]) -> dict[str, str]:
    if not ingredient_ids:
        return {}
    rows = session.execute(
        select(KbIngredient.id, KbIngredient.canonical_name).where(
            KbIngredient.id.in_(ingredient_ids)
        )
    )
    return {ingredient_id: name for ingredient_id, name in rows}


def _rows(session: Session, model):
    return list(session.execute(select(model).order_by(model.id)).scalars())


def build_snapshot(session: Session) -> KnowledgeSnapshot:
    """Read every ingredient and rule into the immutable snapshot the pure cores use."""
    return KnowledgeSnapshot(
        ingredients=tuple(
            IngredientInfo(
                id=row.id,
                canonical_name=row.canonical_name,
                synonyms=tuple(row.synonyms or ()),
                classes=tuple(row.classes or ()),
                narrow_window=bool(row.narrow_window),
                source=row.source or "",
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbIngredient)
        ),
        interaction_rules=tuple(
            InteractionRule(
                id=row.id,
                a=RuleRef(row.a_kind, row.a_ref),
                b=RuleRef(row.b_kind, row.b_ref),
                severity=row.severity,
                explanation_en=row.explanation_en,
                explanation_hi=row.explanation_hi,
                source=row.source,
                source_severity_label=row.source_severity_label or "",
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbInteractionRule)
        ),
        dose_limits=tuple(
            DoseLimitRule(
                id=row.id,
                ingredient_id=row.ingredient_id,
                age_min=row.age_min,
                age_max=row.age_max,
                max_daily_amount=row.max_daily_amount,
                unit=row.unit,
                source=row.source,
                note=row.note or "",
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbDoseLimitRule)
        ),
        monitoring_rules=tuple(
            MonitoringRule(
                id=row.id,
                ingredient_id=row.ingredient_id,
                guidance_en=row.guidance_en,
                guidance_hi=row.guidance_hi,
                keywords=tuple(row.keywords or ()),
                source=row.source,
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbMonitoringRule)
        ),
        condition_rules=tuple(
            ConditionRule(
                id=row.id,
                a=RuleRef(row.a_kind, row.a_ref),
                condition_terms=tuple(row.condition_terms or ()),
                severity=row.severity,
                explanation_en=row.explanation_en,
                explanation_hi=row.explanation_hi,
                source=row.source,
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbConditionRule)
        ),
        separation_rules=tuple(
            SeparationRule(
                id=row.id,
                a_ref=row.a_ref,
                b_ref=row.b_ref,
                min_gap_minutes=row.min_gap_minutes,
                explanation_en=row.explanation_en,
                source=row.source,
                review_status=row.review_status or "",
            )
            for row in _rows(session, KbSeparationRule)
        ),
        dataset_label=get_dataset_label(session),
    )
