"""Finds the JSON object in a model answer that may be wrapped in code fences or prose."""

from __future__ import annotations

import json
from typing import Any

from .types import LLMInvalidJson

_DECODER = json.JSONDecoder()


def extract_json(text: str) -> dict[str, Any]:
    """Return the first JSON object found in `text`.

    Code fences and prose around the object are ignored. Braces inside JSON strings are
    handled by the JSON decoder. Raises LLMInvalidJson when no object can be parsed.
    """
    start = text.find("{")
    while start != -1:
        try:
            value, _ = _DECODER.raw_decode(text, start)
        except ValueError:
            value = None  # not valid JSON from this brace; try the next one
        if isinstance(value, dict):
            return value
        start = text.find("{", start + 1)
    raise LLMInvalidJson("The AI answer did not contain a JSON object.")
