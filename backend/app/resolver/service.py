"""Database side of the resolver: build the knowledge index, link medicines, list candidates."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import ConfirmedMedicine, KbIngredient, KbMedicine, MedicineIngredient
from app.resolver import core
from app.resolver.types import (
    KbIngredientRecord,
    KbMedicineIngredientRecord,
    KbMedicineRecord,
    KnowledgeIndex,
    MatchResult,
)

KB_PROVENANCE = "Knowledge_Base"


def build_knowledge_index(session: Session) -> KnowledgeIndex:
    ingredients = tuple(
        KbIngredientRecord(
            id=row.id,
            canonical_name=row.canonical_name,
            synonyms=tuple(row.synonyms or ()),
            classes=tuple(row.classes or ()),
            narrow_window=bool(row.narrow_window),
        )
        for row in session.execute(select(KbIngredient).order_by(KbIngredient.id)).scalars()
    )
    names = {ingredient.id: ingredient.canonical_name for ingredient in ingredients}
    medicines = []
    rows = session.execute(
        select(KbMedicine)
        .options(selectinload(KbMedicine.ingredients))
        .order_by(KbMedicine.id)
    ).scalars()
    for row in rows:
        links = tuple(
            KbMedicineIngredientRecord(
                ingredient_id=link.ingredient_id,
                name=names.get(link.ingredient_id, link.ingredient_id),
                strength_value=link.strength_value,
                strength_unit=link.strength_unit,
                strength_basis=link.strength_basis,
            )
            for link in sorted(row.ingredients, key=lambda link: link.ingredient_id)
        )
        medicines.append(
            KbMedicineRecord(
                id=row.id,
                brand_name=row.brand_name,
                manufacturer=row.manufacturer,
                generic_name=row.generic_name,
                dosage_form=row.dosage_form,
                ingredients=links,
            )
        )
    return KnowledgeIndex(medicines=tuple(medicines), ingredients=ingredients)


def get_medicine(session: Session, medicine_id: int) -> ConfirmedMedicine | None:
    return session.get(ConfirmedMedicine, medicine_id)


def match_for_medicine(
    session: Session, medicine: ConfirmedMedicine, index: KnowledgeIndex | None = None
) -> MatchResult:
    index = index or build_knowledge_index(session)
    return core.match_medicine(
        medicine.display_name, medicine.brand_name, medicine.manufacturer, index
    )


def link_medicine(
    session: Session,
    medicine: ConfirmedMedicine,
    kb_medicine_id: int,
    *,
    match_type: str = "exact",
) -> ConfirmedMedicine:
    """Link a medicine to a knowledge base record and copy its ingredients.

    Ingredient rows previously copied from the knowledge base are replaced; rows from a
    pack scan, web lookup, or the User are kept. Raises ``LookupError`` for an unknown
    knowledge base record.
    """
    record = session.get(KbMedicine, kb_medicine_id)
    if record is None:
        raise LookupError("knowledge base medicine not found")
    if medicine.id is None:
        session.flush()

    has_confirmed_non_kb = any(
        row.provenance not in (None, KB_PROVENANCE) for row in medicine.ingredients
    )
    for row in list(medicine.ingredients):
        if row.provenance == KB_PROVENANCE:
            session.delete(row)

    index = build_knowledge_index(session)
    kb_record = next(
        (candidate for candidate in index.medicines if candidate.id == kb_medicine_id), None
    )
    if kb_record is not None and not has_confirmed_non_kb:
        for ingredient in kb_record.ingredients:
            session.add(
                MedicineIngredient(
                    medicine_id=medicine.id,
                    name_raw=ingredient.name,
                    canonical_ingredient_id=ingredient.ingredient_id,
                    strength_value=ingredient.strength_value,
                    strength_unit=ingredient.strength_unit,
                    strength_basis=ingredient.strength_basis,
                    provenance=KB_PROVENANCE,
                )
            )

    medicine.kb_medicine_id = kb_medicine_id
    medicine.match_type = match_type
    session.flush()
    # The collection may have been loaded before the old KB rows were deleted.
    session.expire(medicine, ["ingredients"])
    return medicine


def unlink_medicine(session: Session, medicine: ConfirmedMedicine) -> None:
    """Clear a knowledge base link and the ingredient rows that came from it."""
    for row in list(medicine.ingredients):
        if row.provenance == KB_PROVENANCE:
            session.delete(row)
    medicine.kb_medicine_id = None
    medicine.match_type = None
    session.flush()
    session.expire(medicine, ["ingredients"])


def resolve_medicine(
    session: Session,
    medicine: ConfirmedMedicine,
    *,
    auto_link: bool = True,
) -> MatchResult:
    """Match a medicine and auto-link only an unambiguous exact match.

    When no record matches and the medicine has no ingredients from any source it is
    marked ``unidentified`` so the Safety Engine can raise a verification finding
    (Requirement 7.4). A medicine that already has pack, web, or user ingredients is
    not called unidentified.
    """
    result = match_for_medicine(session, medicine)
    if result.match_type == "exact" and auto_link and result.best is not None:
        link_medicine(session, medicine, result.best.kb_medicine_id, match_type="exact")
        return result

    if result.match_type == "exact":
        # An exact match was found but the caller asked not to link it. It still needs
        # the User's confirmation, so expose it as a candidate.
        medicine.match_type = "candidates"
    elif result.match_type == "unidentified":
        has_ingredients = any(ingredient.provenance != KB_PROVENANCE for ingredient in medicine.ingredients)
        medicine.match_type = None if has_ingredients else "unidentified"
    else:
        medicine.match_type = result.match_type
    session.flush()
    return result