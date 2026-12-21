"""Parse how long a course lasts: ``5 days``, ``2 weeks``, ``1 month``, ``ongoing``."""

from __future__ import annotations

from ._text import (
    EN_NUMBER_WORDS,
    HI_NUMBER_WORDS,
    alternation,
    compile_ascii,
    hindi,
    normalize_text,
    to_int,
)
from .types import UNKNOWN_DURATION, Duration

_DAYS_PER_UNIT = {
    "d": 1,
    "day": 1,
    "days": 1,
    "w": 7,
    "wk": 7,
    "wks": 7,
    "week": 7,
    "weeks": 7,
    "mo": 30,
    "mos": 30,
    "mth": 30,
    "mths": 30,
    "month": 30,
    "months": 30,
    **{
        word: days
        for words, days in (
            (hindi("दिन", "दिनों"), 1),
            (hindi("हफ्ता", "हफ्ते", "सप्ताह"), 7),
            (hindi("महीना", "महीने", "महीनों", "महिना", "माह"), 30),
        )
        for word in words
    },
}

_NUM = rf"(?:\d{{1,4}}|{alternation(EN_NUMBER_WORDS)}|{alternation(HI_NUMBER_WORDS)})"
_UNIT = alternation(_DAYS_PER_UNIT)
_COURSE = compile_ascii(
    rf"(?:(?:for|x|×|next|course of|up to|upto|continue for) ?)?(?P<n>{_NUM}) ?(?P<u>{_UNIT})(?: (?:only|course))?"
)

_ONGOING = compile_ascii(
    r"(?:to )?(?:continue|continuing|continuous|continuously|ongoing|on going|long[- ]?term"
    r"|life ?long|lifetime|indefinite|indefinitely"
    r"|continue (?:until|till) further notice|(?:until|till) further notice)"
)
_ONGOING_HI = hindi("लगातार", "जारी रखें", "जारी रखे", "आजीवन", "जीवन भर", "अगले निर्देश तक")


def parse_duration(text: str | None) -> Duration:
    """Parse a course length; unrecognised text gives an unknown Duration.

    A month counts as 30 days and a week as 7. Ranges such as ``5-7 days``
    are not guessed.
    """
    s = normalize_text(text).strip("()[] ")
    if not s:
        return UNKNOWN_DURATION
    m = _COURSE.fullmatch(s)
    if m:
        count = to_int(m["n"])
        if count is not None and count > 0:
            return Duration(days=count * _DAYS_PER_UNIT[m["u"]])
        return UNKNOWN_DURATION
    if _ONGOING.fullmatch(s) or s in _ONGOING_HI:
        return Duration(ongoing=True)
    return UNKNOWN_DURATION
