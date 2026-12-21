"""Parse the amount taken per dose, such as ``2 tabs``, ``1/2`` or ``5 ml``."""

from __future__ import annotations

import re
from decimal import Decimal

from ._text import normalize_text, parse_number_prefix
from .types import UNKNOWN_QUANTITY, Quantity

_UNIT_ALIASES = {
    "tablet": ("tab", "tabs", "tablet", "tablets"),
    "capsule": ("cap", "caps", "capsule", "capsules"),
    "ml": ("ml", "mls", "millilitre", "millilitres", "milliliter", "milliliters"),
    "drop": ("drop", "drops"),
    "puff": ("puff", "puffs"),
    "teaspoon": ("tsp", "tsf", "teaspoon", "teaspoons"),
    "tablespoon": ("tbsp", "tablespoon", "tablespoons"),
    "sachet": ("sachet", "sachets"),
    "unit": ("unit", "units", "iu"),
    "mg": ("mg", "milligram", "milligrams"),
    "mcg": ("mcg", "μg", "microgram", "micrograms"),
    "g": ("g", "gm", "gram", "grams"),
    "injection": ("inj", "injection", "injections"),
    "patch": ("patch", "patches"),
}
_UNITS = {alias: unit for unit, aliases in _UNIT_ALIASES.items() for alias in aliases}

# Article between number and unit, as in "half a tablet".
_ARTICLE = re.compile(r"^an? ")


def parse_dose_quantity(text: str | None) -> Quantity:
    """Parse a per-dose amount; unrecognised or non-positive text gives an unknown Quantity.

    Accepts ``1``, ``½``, ``1/2``, ``0.5``, ``1 1/2``, ``one``, ``half``,
    ``2 tabs``, ``5 ml``, ``5ml``. Ranges such as ``1-2 tabs`` and unknown
    units are not guessed.
    """
    s = normalize_text(text)
    if not s:
        return UNKNOWN_QUANTITY
    parsed = parse_number_prefix(s)
    if parsed is None:
        return UNKNOWN_QUANTITY
    value, rest = parsed
    if value <= Decimal(0):
        return UNKNOWN_QUANTITY
    rest = _ARTICLE.sub("", rest.strip())
    if not rest:
        return Quantity(value, None)
    unit = _UNITS.get(rest)
    if unit is None:
        return UNKNOWN_QUANTITY
    return Quantity(value, unit)
