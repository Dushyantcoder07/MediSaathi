"""Versioned API router. Endpoint modules are registered here as they are built."""

from fastapi import APIRouter

from app.api.v1 import (
    health,
    items,
    knowledge,
    lookup,
    medicines,
    pack_scans,
    prescription_pages,
    prescriptions,
    profiles,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(knowledge.router)
router.include_router(profiles.router)
router.include_router(prescriptions.router)
router.include_router(prescription_pages.router)
router.include_router(items.router)
router.include_router(lookup.router)
router.include_router(pack_scans.router)
router.include_router(medicines.router)
