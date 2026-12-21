"""Pure helpers for knowledge base and web enrichment."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from rapidfuzz import fuzz

from app.schemas.item_fields import FieldValue

_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class TrustedSource:
    domain: str
    tier: str
    note: str = ""


def normalize(value: str | None) -> str:
    return _WHITESPACE.sub(" ", (value or "").casefold().strip())


def load_trusted_sources(path: str | Path) -> list[TrustedSource]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    sources: list[TrustedSource] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        domain = str(row.get("domain") or "").strip().lower()
        tier = str(row.get("tier") or "").strip()
        if not domain or tier not in {"official", "pharmacy_listing"}:
            continue
        sources.append(TrustedSource(domain, tier, str(row.get("note") or "")))
    return sources


def host_of(url: str) -> str:
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"}:
        return ""
    return (parsed.hostname or "").lower().rstrip(".")


def source_for_url(url: str, sources: list[TrustedSource]) -> TrustedSource | None:
    """Return the matching allow-list entry, including subdomains."""
    host = host_of(url)
    if not host:
        return None
    for source in sources:
        domain = source.domain.lower().rstrip(".")
        if host == domain or host.endswith("." + domain):
            return source
    return None


def is_trusted_url(url: str, sources: list[TrustedSource]) -> bool:
    return source_for_url(url, sources) is not None


def item_search_fields(item) -> dict[str, str | None]:
    """The only fields that may leave the application for a web lookup (Req 8.5)."""
    raw = item.fields or {}

    def value(name: str) -> str | None:
        field = raw.get(name)
        if isinstance(field, FieldValue):
            return field.value
        if isinstance(field, dict):
            return field.get("value")
        return None

    return {
        "medicine_name": value("medicine_name"),
        "manufacturer": value("manufacturer"),
        "dosage_form": value("dosage_form"),
    }


def build_search_query(item) -> str:
    """Build the provider query from exactly name, manufacturer, and dosage form."""
    fields = item_search_fields(item)
    return " ".join(
        str(fields[name]).strip()
        for name in ("medicine_name", "manufacturer", "dosage_form")
        if fields[name] and str(fields[name]).strip()
    )


def cache_key(fields: dict[str, str | None]) -> str:
    normalized = {
        name: normalize(fields.get(name))
        for name in ("medicine_name", "manufacturer", "dosage_form")
    }
    return hashlib.sha256(
        json.dumps(normalized, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _similarity(left: str | None, right: str | None) -> float:
    if not left or not right:
        return 0.0
    return float(fuzz.ratio(normalize(left), normalize(right)))


def score_candidate(
    *,
    query_name: str | None,
    query_manufacturer: str | None,
    query_form: str | None,
    candidate_name: str | None,
    candidate_manufacturer: str | None,
    candidate_form: str | None,
) -> float:
    """Name similarity weight 0.7, manufacturer 0.3 when supplied, form preference."""
    name_score = _similarity(query_name, candidate_name)
    if query_manufacturer:
        score = 0.7 * name_score + 0.3 * _similarity(
            query_manufacturer, candidate_manufacturer
        )
    else:
        score = name_score
    if query_form and candidate_form and normalize(query_form) == normalize(candidate_form):
        score += 5.0
    return round(min(score, 100.0), 1)


def strength_text(value, unit: str | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return f"{text} {unit}" if unit else text