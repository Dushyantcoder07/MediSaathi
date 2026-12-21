"""Curated phrase rendering (Requirements 17.1 to 17.5).

Pure apart from reading the phrase files once. Parameters (doses, strengths, numbers) are
inserted exactly as given, never translated or reformatted (Requirement 17.4). A missing
Marwari phrase falls back to Hindi and says so (Requirement 17.5); a missing Hindi phrase
falls back to English.
"""

from __future__ import annotations

import json
import re
import string
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

PHRASE_DIR = Path(__file__).resolve().parent.parent / "data" / "phrases"
LANGUAGES = ("en", "hi", "mwr")
_FALLBACK = {"mwr": "hi", "hi": "en", "en": None}
_DIGITS = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class Rendered:
    text: str
    language_used: str
    fallback_used: bool = False
    reviewed: bool = True  # False for draft Marwari text


@lru_cache(maxsize=None)
def load_phrases(language: str) -> dict[str, tuple[str, bool]]:
    """Key -> (text, reviewed). Marwari entries are objects with a ``reviewed`` flag."""
    path = PHRASE_DIR / f"{language}.json"
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    phrases: dict[str, tuple[str, bool]] = {}
    for key, value in raw.items():
        if key.startswith("_"):
            continue
        if isinstance(value, dict):
            if isinstance(value.get("text"), str):
                phrases[key] = (value["text"], bool(value.get("reviewed", False)))
        elif isinstance(value, str):
            phrases[key] = (value, True)
    return phrases


class _Verbatim(string.Formatter):
    """Inserts parameters as plain text; unknown placeholders stay visible as written."""

    def get_value(self, key, args, kwargs):
        if isinstance(key, str) and key in kwargs:
            return kwargs[key]
        return "{" + str(key) + "}"

    def format_field(self, value, format_spec):
        if isinstance(value, (list, tuple)):
            return ", ".join(str(v) for v in value)
        return str(value)


_FORMATTER = _Verbatim()


def fill(template: str, params: Mapping[str, Any] | None) -> str:
    try:
        return _FORMATTER.vformat(template, (), dict(params or {}))
    except (ValueError, IndexError):
        return template  # a malformed template is shown as written, never raises


def render_phrase(key: str, language: str, params: Mapping[str, Any] | None = None) -> Rendered:
    """Render ``key`` in ``language``. Never raises; never returns a raw key when English
    has the phrase."""
    lang = language if language in LANGUAGES else "en"
    requested = lang
    while lang is not None:
        entry = load_phrases(lang).get(key)
        if entry is not None:
            text, reviewed = entry
            return Rendered(fill(text, params), lang, lang != requested, reviewed)
        lang = _FALLBACK[lang]
    return Rendered(key, "en", True)


def digit_runs(text: str) -> list[str]:
    return sorted(_DIGITS.findall(text or ""))


def numbers_preserved(source: str, translated: str) -> bool:
    """Every ASCII digit run of the source appears in the translation at least as often
    (Requirement 17.7). Devanagari digits in the output do not count."""
    remaining = digit_runs(translated)
    for run in digit_runs(source):
        if run in remaining:
            remaining.remove(run)
        else:
            return False
    return True
