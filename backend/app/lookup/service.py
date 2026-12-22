"""Knowledge base and web enrichment suggestions (Requirements 8 and 9).

Suggestions are Product_Details only. They never carry regimen fields, never modify the
knowledge base, and are never applied until the User confirms them.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.errors import AppError, ErrorCode
from app.extraction.service import ExtractionFailed, GroundedProduct, extract_web_product
from app.knowledge.service import ingredient_names
from app.llm_gateway import LLMError, LLMRateLimited, LLMUnavailable, get_gateway
from app.lookup.core import (
    build_search_query,
    cache_key,
    item_search_fields,
    load_trusted_sources,
    score_candidate,
    source_for_url,
    strength_text,
)
from app.models import (
    EnrichmentSuggestion,
    KbMedicine,
    LookupCache,
    PatientProfile,
    Prescription,
    PrescriptionItem,
)
from app.models.common import utcnow
from app.schemas.item_fields import (
    ITEM_FIELD_NAMES,
    PRODUCT_DETAIL_FIELD_NAMES,
    FieldValue,
    Provenance,
)
from app.schemas.lookup import ProductDetails, ProductIngredient
from app.search_gateway import SearchRequest, SearchUnavailable, get_search_gateway

MAX_SUGGESTIONS = 5
MIN_KB_SCORE = 40.0
WEB_TIMEOUT_SECONDS = 30.0


class LookupUnavailable(Exception):
    """Web lookup cannot be completed. The reason is safe to log and map."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _fields(item: PrescriptionItem) -> dict[str, FieldValue]:
    raw = item.fields or {}
    result: dict[str, FieldValue] = {}
    for name in ITEM_FIELD_NAMES:
        value = raw.get(name)
        if isinstance(value, dict):
            result[name] = FieldValue.model_validate(value)
        elif isinstance(value, FieldValue):
            result[name] = value
        else:
            result[name] = FieldValue()
    return result


def _kb_product(session: Session, medicine: KbMedicine) -> ProductDetails:
    ids = {link.ingredient_id for link in medicine.ingredients}
    names = ingredient_names(session, ids)
    ingredients = [
        ProductIngredient(
            name=names.get(link.ingredient_id, link.ingredient_id),
            strength=strength_text(link.strength_value, link.strength_unit),
        )
        for link in sorted(medicine.ingredients, key=lambda link: link.ingredient_id)
    ]
    strength = ingredients[0].strength if len(ingredients) == 1 else None
    return ProductDetails(
        brand_name=medicine.brand_name,
        manufacturer=medicine.manufacturer,
        strength=strength,
        dosage_form=medicine.dosage_form,
        ingredients=ingredients,
    )


def _kb_score(fields: dict[str, str | None], medicine: KbMedicine) -> float:
    names = [medicine.brand_name, medicine.generic_name]
    scores = [
        score_candidate(
            query_name=fields["medicine_name"],
            query_manufacturer=fields["manufacturer"],
            query_form=fields["dosage_form"],
            candidate_name=name,
            candidate_manufacturer=medicine.manufacturer,
            candidate_form=medicine.dosage_form,
        )
        for name in names
        if name
    ]
    return max(scores) if scores else 0.0


def _clear_suggested(session: Session, item_id: int) -> None:
    session.execute(
        delete(EnrichmentSuggestion).where(
            EnrichmentSuggestion.item_id == item_id,
            EnrichmentSuggestion.state == "suggested",
        )
    )


def kb_suggestions(
    session: Session, item: PrescriptionItem, limit: int = MAX_SUGGESTIONS
) -> list[EnrichmentSuggestion]:
    """Search the knowledge base by name, manufacturer, and dosage form."""
    search = item_search_fields(item)
    if not (search["medicine_name"] or "").strip():
        _clear_suggested(session, item.id)
        session.commit()
        return []
    medicines = list(
        session.execute(
            select(KbMedicine)
            .options(selectinload(KbMedicine.ingredients))
            .order_by(KbMedicine.id)
        ).scalars()
    )
    scored = [
        (score, medicine)
        for medicine in medicines
        if (score := _kb_score(search, medicine)) >= MIN_KB_SCORE
    ]
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))

    _clear_suggested(session, item.id)
    suggestions: list[EnrichmentSuggestion] = []
    for score, medicine in scored[:limit]:
        product = _kb_product(session, medicine)
        suggestion = EnrichmentSuggestion(
            item_id=item.id,
            source_type="kb",
            payload=product.model_dump(mode="json"),
            source_url=None,
            source_snippet=medicine.source,
            source_tier=None,
            retrieved_at=utcnow(),
            match_score=score,
            state="suggested",
            sources=[medicine.source],
        )
        session.add(suggestion)
        suggestions.append(suggestion)
    session.commit()
    for suggestion in suggestions:
        session.refresh(suggestion)
    return suggestions


def _trusted_sources(settings: Settings):
    path = Path(settings.trusted_sources_file)
    if not path.is_file():
        path = Path(__file__).resolve().parent.parent / "data" / path.name
    return load_trusted_sources(path)


def _cached(session: Session, key: str, ttl_days: int) -> dict | None:
    row = session.get(LookupCache, key)
    if row is None:
        return None
    if utcnow() - row.retrieved_at > timedelta(days=ttl_days):
        session.delete(row)
        session.commit()
        return None
    return row.payload


def _suggestion_payloads(suggestions: list[EnrichmentSuggestion]) -> list[dict]:
    return [
        {
            "payload": suggestion.payload,
            "source_url": suggestion.source_url,
            "source_snippet": suggestion.source_snippet,
            "source_tier": suggestion.source_tier,
            "retrieved_at": suggestion.retrieved_at.isoformat()
            if suggestion.retrieved_at
            else None,
            "match_score": suggestion.match_score,
            "sources": list(suggestion.sources or []),
        }
        for suggestion in suggestions
    ]


def _store_web_suggestions(
    session: Session, item: PrescriptionItem, records: list[dict]
) -> list[EnrichmentSuggestion]:
    _clear_suggested(session, item.id)
    suggestions: list[EnrichmentSuggestion] = []
    for record in records:
        retrieved_at = record.get("retrieved_at")
        if isinstance(retrieved_at, str):
            retrieved_at = datetime.fromisoformat(retrieved_at)
        suggestion = EnrichmentSuggestion(
            item_id=item.id,
            source_type="web",
            payload=record.get("payload") or {},
            source_url=record.get("source_url"),
            source_snippet=record.get("source_snippet"),
            source_tier=record.get("source_tier"),
            retrieved_at=retrieved_at,
            match_score=record.get("match_score"),
            state="suggested",
            sources=list(record.get("sources") or []),
        )
        session.add(suggestion)
        suggestions.append(suggestion)
    session.commit()
    for suggestion in suggestions:
        session.refresh(suggestion)
    return suggestions


def _grounded_payload(product: GroundedProduct) -> ProductDetails:
    ingredients = [
        ProductIngredient(name=ingredient.name.value, strength=ingredient.strength.value)
        for ingredient in product.ingredients
        if ingredient.name.value
    ]
    return ProductDetails(
        brand_name=product.fields["brand_name"].value,
        manufacturer=product.fields["manufacturer"].value,
        strength=product.fields["strength"].value,
        dosage_form=product.fields["dosage_form"].value,
        ingredients=ingredients,
    )


def _first_snippet(product: GroundedProduct, fallback: str) -> str:
    for field in product.fields.values():
        if field.source_snippet:
            return field.source_snippet
    for ingredient in product.ingredients:
        if ingredient.name.source_snippet:
            return ingredient.name.source_snippet
        if ingredient.strength.source_snippet:
            return ingredient.strength.source_snippet
    return fallback[:300]


def _extract_web_with_retry(
    page_text: str,
    medicine_name: str,
    gateway,
    settings: Settings,
) -> GroundedProduct:
    """Extract one page, retrying a transient provider failure once.

    A hosted model can return a one-off 5xx or time out. A single retry keeps a flaky
    page from discarding the other trusted results. Permanent errors still propagate.
    """
    try:
        return extract_web_product(
            page_text,
            medicine_name,
            gateway,
            settings,
            timeout_s=min(WEB_TIMEOUT_SECONDS, settings.llm_timeout_seconds),
        )
    except (LLMUnavailable, LLMRateLimited) as exc:
        retry_after = getattr(exc, "retry_after", None) or 0.5
        time.sleep(min(max(float(retry_after), 0.5), 2.0))
        return extract_web_product(
            page_text,
            medicine_name,
            gateway,
            settings,
            timeout_s=min(WEB_TIMEOUT_SECONDS, settings.llm_timeout_seconds),
        )


def _web_records(
    item: PrescriptionItem,
    settings: Settings,
    gateway,
) -> list[dict]:
    search_fields = item_search_fields(item)
    query = build_search_query(item)
    if not query:
        return []

    sources = _trusted_sources(settings)
    llm = get_gateway(settings)
    try:
        hits = gateway.search(
            SearchRequest(
                query=query,
                include_domains=tuple(source.domain for source in sources),
                max_results=MAX_SUGGESTIONS,
                timeout_s=float(settings.search_timeout_seconds),
            )
        )
    except SearchUnavailable as exc:
        raise LookupUnavailable(str(exc.reason)) from None

    merged: dict[str, dict] = {}
    for hit in hits:
        trusted = source_for_url(hit.url, sources)
        if trusted is None:
            continue
        try:
            product = _extract_web_with_retry(
                hit.text,
                search_fields["medicine_name"] or "",
                llm,
                settings,
            )
        except (LLMError, ExtractionFailed):
            # Any extraction failure makes the online lookup unavailable (Req 8.16).
            raise LookupUnavailable("extraction_unavailable") from None
        if not product.ingredients:
            # A web suggestion needs at least one grounded active ingredient (design 9).
            continue
        payload = _grounded_payload(product)
        key = payload.model_dump_json()
        snippet = _first_snippet(product, hit.text)
        score = score_candidate(
            query_name=search_fields["medicine_name"],
            query_manufacturer=search_fields["manufacturer"],
            query_form=search_fields["dosage_form"],
            candidate_name=payload.brand_name or search_fields["medicine_name"],
            candidate_manufacturer=payload.manufacturer,
            candidate_form=payload.dosage_form,
        )
        if key in merged:
            existing = merged[key]
            if hit.url not in existing["sources"]:
                existing["sources"].append(hit.url)
            continue
        merged[key] = {
            "payload": payload.model_dump(mode="json"),
            "source_url": hit.url,
            "source_snippet": snippet,
            "source_tier": trusted.tier,
            "retrieved_at": utcnow().isoformat(),
            "match_score": score,
            "sources": [hit.url],
        }
    return list(merged.values())


def web_suggestions(
    session: Session, item: PrescriptionItem, settings: Settings
) -> list[EnrichmentSuggestion]:
    """Run an online lookup, after checking configuration and User consent."""
    gateway = get_search_gateway(settings)
    if not gateway.is_configured():
        raise LookupUnavailable("not_configured")

    prescription = session.get(Prescription, item.prescription_id)
    profile = (
        session.get(PatientProfile, prescription.profile_id) if prescription else None
    )
    if profile is None or profile.web_consent_at is None:
        raise LookupUnavailable("consent_required")

    search_fields = item_search_fields(item)
    key = cache_key(search_fields)
    cached = _cached(session, key, settings.lookup_cache_ttl_days)
    if cached is not None:
        return _store_web_suggestions(session, item, cached.get("suggestions", []))

    records = _web_records(item, settings, gateway)
    session.add(
        LookupCache(
            key=key,
            payload={"suggestions": records},
            retrieved_at=utcnow(),
        )
    )
    session.commit()
    return _store_web_suggestions(session, item, records)


def get_suggestion(
    session: Session, suggestion_id: int
) -> EnrichmentSuggestion | None:
    return session.get(EnrichmentSuggestion, suggestion_id)


def apply_suggestion(
    session: Session,
    item: PrescriptionItem,
    suggestion: EnrichmentSuggestion,
    fields_to_apply: list[str] | None,
) -> PrescriptionItem:
    """Write confirmed Product_Details into the item and keep it in review."""
    if item.state == "accepted":
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "This medicine has already been accepted. Edit it on the medicines screen.",
            400,
        )
    payload = ProductDetails.model_validate(suggestion.payload)
    fields = _fields(item)
    rx_stated = dict(item.rx_stated or {})
    provenance = (
        Provenance.KNOWLEDGE_BASE
        if suggestion.source_type == "kb"
        else Provenance.WEB_LOOKUP
    )
    selected = (
        fields_to_apply
        if fields_to_apply is not None
        else list(PRODUCT_DETAIL_FIELD_NAMES)
    )

    for name in selected:
        if name not in PRODUCT_DETAIL_FIELD_NAMES:
            continue
        if name == "active_ingredient":
            if not payload.ingredients:
                continue
            value = "; ".join(
                " ".join(part for part in (ingredient.name, ingredient.strength) if part)
                for ingredient in payload.ingredients
            )
        else:
            value = getattr(payload, name)
        if value is None or not str(value).strip():
            continue
        existing = fields.get(name)
        if (
            name in {"strength", "active_ingredient"}
            and existing is not None
            and existing.provenance == Provenance.PRESCRIPTION
            and existing.value
            and not rx_stated.get(name)
        ):
            rx_stated[name] = existing.value
        fields[name] = FieldValue(
            value=str(value),
            provenance=provenance,
            original_value=str(value),
            uncertain=False,
            confirmed=False,
            source_snippet=suggestion.source_snippet,
            source_url=suggestion.source_url,
            retrieved_at=suggestion.retrieved_at,
        )

    item.fields = {
        name: field.model_dump(mode="json") for name, field in fields.items()
    }
    item.rx_stated = rx_stated
    item.state = "pending"
    suggestion.state = "applied"
    session.commit()
    session.refresh(item)
    return item