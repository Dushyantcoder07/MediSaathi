"""Versioned API router. Endpoint modules are added here by later tasks."""

from fastapi import APIRouter

from app.api.v1 import prescription_pages

router = APIRouter()
router.include_router(prescription_pages.router)
