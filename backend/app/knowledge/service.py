"""Read access to the Medicine Knowledge Base.

The loader lives in :mod:`app.knowledge.seed`; this module is the small query surface used by
API routes and later by the resolver, lookup, and safety services.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import KbDataset, KbIngredient, KbMedicine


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