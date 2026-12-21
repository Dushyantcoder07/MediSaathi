"""Text helpers shared by the regimen parsers. Private to this package."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Iterable

# Inputs longer than this are treated as unrecognised. Real frequency, dose,
# duration and meal-relation fields are short; the cap keeps regex work bounded.
MAX_TEXT_LENGTH = 500

_VULGAR_FRACTIONS = {
    "½": "1/2",
    "⅓": "1/3",
    "⅔": "2/3",
    "¼": "1/4",
    "¾": "3/4",
    "⅛": "1/8",
}
_VULGAR_RE = re.compile("[" + "".join(_VULGAR_FRACTIONS) + "]")

_TRANSLATE = str.maketrans(
    {
        **{ord("०") + i: str(i) for i in range(10)},  # Devanagari digits
        **{ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"},
        **{ord(c): None for c in "\u200b\u200c\u200d\ufeff"},  # zero-width
    }
)
_LETTER_DOT_RE = re.compile(r"(?<=[a-z])\.")


def compile_ascii(pattern: str) -> re.Pattern[str]:
    """Compile with ASCII-only ``\\d`` and ``\\w`` so other scripts' digits never match."""
    return re.compile(pattern, re.ASCII)


def normalize_text(value: object) -> str:
    """Return lower-case text with single spaces, ASCII digits and ASCII dashes.

    Anything that is not a string becomes ``""``. Dots after letters are
    removed (``o.d.`` becomes ``od``, ``a.m.`` becomes ``am``), vulgar
    fractions are spelled out (``1½`` becomes ``1 1/2``), and the Devanagari
    nukta and chandrabindu are folded so spelling variants compare equal.
    """
    if not isinstance(value, str):
        return ""
    s = _VULGAR_RE.sub(lambda m: " " + _VULGAR_FRACTIONS[m.group()], value)
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u2044", "/")
    s = s.translate(_TRANSLATE)
    s = s.replace("\u093c", "").replace("\u0901", "\u0902")
    s = s.lower()
    s = _LETTER_DOT_RE.sub("", s)
    s = " ".join(s.split())
    return s if len(s) <= MAX_TEXT_LENGTH else ""


def hindi(*words: str) -> tuple[str, ...]:
    """Normalise Hindi literals the same way as input text."""
    return tuple(normalize_text(w) for w in words)


# English number words used in "twice a day", "every eight hours", "two tabs".
EN_NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twelve": 12,
}

HI_NUMBER_WORDS = {
    normalize_text(word): number
    for word, number in {
        "एक": 1,
        "दो": 2,
        "तीन": 3,
        "चार": 4,
        "पाँच": 5,
        "पांच": 5,
        "छह": 6,
        "छः": 6,
        "सात": 7,
        "आठ": 8,
        "नौ": 9,
        "दस": 10,
        "बारह": 12,
    }.items()
}


def alternation(words: Iterable[str]) -> str:
    """Regex alternation of the given words, longest first."""
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def to_int(token: str) -> int | None:
    """Convert a short digit string or an English/Hindi number word to an int."""
    if token.isascii() and token.isdigit():
        return int(token)
    return EN_NUMBER_WORDS.get(token) or HI_NUMBER_WORDS.get(token)


_MIXED = compile_ascii(r"(\d{1,6}) (\d{1,6}) ?/ ?(\d{1,6})")
_FRACTION = compile_ascii(r"(\d{1,6}) ?/ ?(\d{1,6})")
_DECIMAL = compile_ascii(r"\d{1,6}(?:\.\d{1,30})?|\.\d{1,30}")
_WORD = compile_ascii(r"(half|quarter|one|two|three|four|five|six|seven|eight|nine|ten)(?![a-z])")
_WORD_VALUES = {
    "half": Decimal("0.5"),
    "quarter": Decimal("0.25"),
    **{w: Decimal(n) for w, n in EN_NUMBER_WORDS.items()},
}


def parse_number_prefix(text: str) -> tuple[Decimal, str] | None:
    """Read a number at the start of already-normalised text.

    Understands ``2``, ``0.5``, ``1/2``, ``1 1/2`` and English words such as
    ``one`` or ``half``. Returns the value and the unread rest of the text, or
    ``None`` when the text does not start with a number (or has a zero
    denominator).
    """
    m = _MIXED.match(text)
    if m:
        denominator = int(m[3])
        if denominator == 0:
            return None
        return Decimal(int(m[1])) + Decimal(int(m[2])) / Decimal(denominator), text[m.end():]
    m = _FRACTION.match(text)
    if m:
        denominator = int(m[2])
        if denominator == 0:
            return None
        return Decimal(int(m[1])) / Decimal(denominator), text[m.end():]
    m = _DECIMAL.match(text)
    if m:
        return Decimal(m.group()), text[m.end():]
    m = _WORD.match(text)
    if m:
        return _WORD_VALUES[m.group(1)], text[m.end():]
    return None
