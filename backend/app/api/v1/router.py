"""Versioned API router. Endpoint modules are registered here as they are built."""

from fastapi import APIRouter

from app.api.v1 import (
    dashboard,
    demo,
    doses,
    health,
    instructions,
    items,
    knowledge,
    lookup,
    medicines,
    pack_scans,
    prescription_pages,
    prescriptions,
    profiles,
    safety,
    schedule,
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
router.include_router(safety.router)
router.include_router(schedule.router)
router.include_router(doses.router)
router.include_router(instructions.router)
router.include_router(dashboard.router)
router.include_router(demo.router)
