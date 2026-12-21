"""Medicine Knowledge Base meta and autocomplete endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import AppError, ErrorCode
from app.knowledge import service as knowledge_service
from app.schemas.knowledge import KbIngredientStrength, KbMedicineRead, KbMeta

router = APIRouter(prefix="/kb", tags=["knowledge"])


@router.get("/meta", response_model=KbMeta)
def get_kb_meta(db: Session = Depends(get_db)) -> KbMeta:
    """Return the dataset name, version, and Dataset_Label (Requirement 6.10)."""
    dataset = knowledge_service.get_dataset(db)
    if dataset is None:
        raise AppError(
            ErrorCode.NOT_FOUND,
            "The medicine knowledge base has not been loaded yet.",
            404,
        )
    return KbMeta(
        name=dataset.name,
        version=dataset.version,
        dataset_label=dataset.label,
        is_demonstration=dataset.is_demonstration,
        loaded_at=dataset.loaded_at,
    )


@router.get("/medicines", response_model=list[KbMedicineRead])
def search_kb_medicines(
    q: str = "",
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[KbMedicineRead]:
    """Search knowledge base medicines by brand or generic name for autocomplete."""
    medicines = knowledge_service.search_medicines(db, q, limit)
    ids = {link.ingredient_id for medicine in medicines for link in medicine.ingredients}
    names = knowledge_service.ingredient_names(db, ids)
    return [
        KbMedicineRead(
            id=medicine.id,
            brand_name=medicine.brand_name,
            manufacturer=medicine.manufacturer,
            generic_name=medicine.generic_name,
            dosage_form=medicine.dosage_form,
            therapeutic_class=medicine.therapeutic_class,
            indication_text=medicine.indication_text,
            indication_source=medicine.indication_source,
            ingredients=[
                KbIngredientStrength(
                    name=names.get(link.ingredient_id, link.ingredient_id),
                    strength_value=link.strength_value,
                    strength_unit=link.strength_unit,
                    strength_basis=link.strength_basis,
                )
                for link in medicine.ingredients
            ],
        )
        for medicine in medicines
    ]