"""Pack name comparison used before applying Pack_Scan values (Requirement 9.7)."""

from __future__ import annotations

from rapidfuzz import fuzz

from app.extraction.grounding import normalize_text

PACK_NAME_THRESHOLD = 60


def pack_name_mismatch(
    pack_brand: str | None,
    item_medicine_name: str | None,
    item_brand_name: str | None,
) -> bool:
    """True when the pack name is missing or does not approximately match the item."""
    if not pack_brand or not pack_brand.strip():
        return True
    pack = normalize_text(pack_brand)
    candidates = [normalize_text(name) for name in (item_medicine_name, item_brand_name) if name]
    candidates = [name for name in candidates if name]
    if not candidates:
        return True
    return max(fuzz.ratio(pack, candidate) for candidate in candidates) < PACK_NAME_THRESHOLD