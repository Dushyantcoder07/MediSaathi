"""Parse and format how often a medicine is taken, and compute units per day."""

from __future__ import annotations

from decimal import Decimal

from ._text import (
    EN_NUMBER_WORDS,
    HI_NUMBER_WORDS,
    alternation,
    compile_ascii,
    hindi,
    normalize_text,
    parse_number_prefix,
    to_int,
)
from .types import (
    AS_NEEDED,
    UNKNOWN_FREQUENCY,
    FrequencyKind,
    FrequencySpec,
    Quantity,
    make_fixed_times,
    make_interval,
    make_pattern,
    make_times_per_day,
)

# ---------------------------------------------------------------------------
# As needed (SOS, PRN and similar phrases, English and Hindi)
# ---------------------------------------------------------------------------

_AS_NEEDED_EN = compile_ascii(
    r"(?<![a-z])(?:sos|prn)(?![a-z])"
    r"|as (?:and when )?(?:needed|required|necessary)"
    r"|(?:when|whenever|if) (?:needed|required|necessary)"
)
_AS_NEEDED_HI = hindi(
    "जरूरत पड़ने पर",
    "जरुरत पड़ने पर",
    "जरूरत होने पर",
    "जरूरत हो तो",
    "जरूरत पड़े तो",
    "जरूरत के अनुसार",
    "आवश्यकता होने पर",
    "आवश्यकता पड़ने पर",
    "आवश्यकतानुसार",
)

# ---------------------------------------------------------------------------
# Explicit patterns such as 1-0-1 or 1/2-0-1/2
# ---------------------------------------------------------------------------

_PATTERN_ENTRY = compile_ascii(r"[0-9./ ]+")


def _parse_pattern(s: str) -> FrequencySpec | None:
    parts = [p.strip() for p in s.split("-")]
    if len(parts) not in (3, 4):
        return None
    entries: list[Decimal] = []
    for part in parts:
        if not _PATTERN_ENTRY.fullmatch(part):
            return None
        parsed = parse_number_prefix(part)
        if parsed is None or parsed[1].strip():
            return None
        entries.append(parsed[0])
    if not any(e > 0 for e in entries):
        return None
    return make_pattern(entries)


# ---------------------------------------------------------------------------
# Latin abbreviations: OD, BD, TDS, QID, HS
# ---------------------------------------------------------------------------

# HS (at bedtime) is once a day. The bedtime part is a Meal_Relation, so callers
# should also run parse_meal_relation on the same text.
_ABBREVIATIONS = {
    "od": 1,
    "qd": 1,
    "hs": 1,
    "bd": 2,
    "bid": 2,
    "tds": 3,
    "tid": 3,
    "qid": 4,
    "qds": 4,
}


def _parse_abbreviation(s: str) -> FrequencySpec | None:
    count = _ABBREVIATIONS.get(s.replace(" ", ""))
    return make_times_per_day(count) if count else None


# ---------------------------------------------------------------------------
# Intervals: every 8 hours, 8 hourly, q8h
# ---------------------------------------------------------------------------

_EN_NUM = rf"(?:\d{{1,3}}|{alternation(EN_NUMBER_WORDS)})"
_INTERVALS = (
    compile_ascii(rf"(?:every|q|after every|each) ?(?P<n>{_EN_NUM}) ?(?:hours?|hrs?|h)"),
    compile_ascii(rf"(?P<n>{_EN_NUM})[ -]?(?:hourly|hrly)"),
)

_HI_NUM = rf"(?:\d{{1,3}}|{alternation(HI_NUMBER_WORDS)})"
_HI_INTERVALS = (
    compile_ascii(rf"हर ?(?P<n>{_HI_NUM}) ?(?:घंटे|घण्टे|घंटा)(?: ?(?:में|पर|के अंतराल पर|के अंतराल में))?"),
    compile_ascii(rf"(?P<n>{_HI_NUM}) ?(?:घंटे|घण्टे) के अंतराल (?:पर|में)"),
)


def _match_interval(s: str, patterns: tuple) -> FrequencySpec | None:
    for rx in patterns:
        m = rx.fullmatch(s)
        if m:
            hours = to_int(m["n"])
            if hours is not None and 1 <= hours <= 24:
                return make_interval(hours)
    return None


# ---------------------------------------------------------------------------
# Counts per day: twice daily, three times a day, 2x daily
# ---------------------------------------------------------------------------

_ADVERB_COUNTS = {"once": 1, "twice": 2, "thrice": 3}
_TIMES_PER_DAY = (
    compile_ascii(r"(?P<n>once|twice|thrice) (?:(?:a|per|each|every|in a) )?(?:day|daily)"),
    compile_ascii(
        rf"(?P<n>{_EN_NUM}) ?(?:times?|x)(?: ?(?:a|per|each|every|in a|/))? ?(?:day|daily)"
    ),
)
_DAILY = compile_ascii(r"daily|everyday|every day|each day|per day")

_HI_TIMES_PER_DAY = (
    compile_ascii(rf"(?:दिन में|रोज|रोजाना|प्रतिदिन|हर दिन) ?(?P<n>{_HI_NUM}) ?बार"),
    compile_ascii(rf"(?P<n>{_HI_NUM}) ?बार (?:दिन में|रोज|रोजाना|प्रतिदिन)"),
)
_HI_DAILY = compile_ascii(r"रोज|रोजाना|प्रतिदिन|हर दिन")


def _parse_times_per_day(s: str) -> FrequencySpec | None:
    for rx in _TIMES_PER_DAY:
        m = rx.fullmatch(s)
        if m:
            count = _ADVERB_COUNTS.get(m["n"]) or to_int(m["n"])
            if count is not None and 1 <= count <= 24:
                return make_times_per_day(count)
            return None
    if _DAILY.fullmatch(s):
        return make_times_per_day(1)
    return None


def _parse_hindi(s: str) -> FrequencySpec | None:
    for rx in _HI_TIMES_PER_DAY:
        m = rx.fullmatch(s)
        if m:
            count = to_int(m["n"])
            if count is not None and 1 <= count <= 24:
                return make_times_per_day(count)
            return None
    if _HI_DAILY.fullmatch(s):
        return make_times_per_day(1)
    return _match_interval(s, _HI_INTERVALS)


# ---------------------------------------------------------------------------
# Explicit clock times: at 8 AM and 8 PM, 08:00, 20:00
# ---------------------------------------------------------------------------

_TIME_PREFIX = compile_ascii(r"(?:(?:daily|everyday|every day) )?(?:(?:at|@) ?)?")
_TIME_SPLIT = compile_ascii(r" ?(?:,|;|&|/| and | then )+ ?")
_TIME_PART = compile_ascii(
    r"(?:(?:at|@) ?)?(?P<h>[0-9]{1,2})(?::(?P<m>[0-9]{2}))? ?(?P<ap>am|pm)?(?: ?(?:hrs|hours|hr|h))?"
)


def _parse_clock_time(part: str) -> str | None:
    m = _TIME_PART.fullmatch(part)
    if not m:
        return None
    hour = int(m["h"])
    minute = int(m["m"]) if m["m"] else 0
    meridiem = m["ap"]
    # A bare number such as "8" is a quantity or interval, not a time.
    if m["m"] is None and meridiem is None:
        return None
    if minute > 59:
        return None
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    elif hour > 23:
        return None
    return f"{hour:02d}:{minute:02d}"


def _parse_fixed_times(s: str) -> FrequencySpec | None:
    s = s[_TIME_PREFIX.match(s).end():]  # type: ignore[union-attr]
    times: list[str] = []
    for part in _TIME_SPLIT.split(s):
        part = part.strip()
        if not part:
            continue
        clock = _parse_clock_time(part)
        if clock is None:
            return None
        times.append(clock)
    return make_fixed_times(times) if times else None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_frequency(text: str | None) -> FrequencySpec:
    """Turn frequency text into a FrequencySpec; unrecognised text gives kind UNKNOWN."""
    s = normalize_text(text).strip("()[] ")
    if not s:
        return UNKNOWN_FREQUENCY
    if _AS_NEEDED_EN.search(s) or any(phrase in s for phrase in _AS_NEEDED_HI):
        return AS_NEEDED
    for parse in (
        _parse_pattern,
        _parse_abbreviation,
        lambda t: _match_interval(t, _INTERVALS),
        _parse_times_per_day,
        _parse_fixed_times,
        _parse_hindi,
    ):
        spec = parse(s)
        if spec is not None:
            return spec
    return UNKNOWN_FREQUENCY


_TIMES_PER_DAY_LABELS = {1: "OD", 2: "BD", 3: "TDS", 4: "QID"}


def _format_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")


def format_frequency(spec: FrequencySpec) -> str:
    """Canonical text for a spec. ``parse_frequency`` reads it back to an equal spec.

    Examples: ``1-0-1``, ``BD``, ``every 8 hours``, ``at 08:00 and 20:00``,
    ``SOS``. An unknown spec formats as an empty string.
    """
    kind = spec.kind
    if kind is FrequencyKind.PATTERN and spec.pattern:
        return "-".join(_format_decimal(e) for e in spec.pattern)
    if kind is FrequencyKind.TIMES_PER_DAY and spec.doses_per_day:
        label = _TIMES_PER_DAY_LABELS.get(spec.doses_per_day)
        return label or f"{spec.doses_per_day} times a day"
    if kind is FrequencyKind.FIXED_TIMES and spec.fixed_times:
        times = list(spec.fixed_times)
        if len(times) == 1:
            return f"at {times[0]}"
        return f"at {', '.join(times[:-1])} and {times[-1]}"
    if kind is FrequencyKind.INTERVAL and spec.interval_hours:
        return f"every {spec.interval_hours} hours"
    if kind is FrequencyKind.AS_NEEDED:
        return "SOS"
    return ""


def _per_dose_value(quantity: Quantity | Decimal | int | None) -> Decimal | None:
    if isinstance(quantity, Quantity):
        value = quantity.value
    elif isinstance(quantity, (Decimal, int)) and not isinstance(quantity, bool):
        value = Decimal(quantity)
    else:
        value = None
    return value if value is not None and value > 0 else None


def daily_units(
    spec: FrequencySpec, quantity: Quantity | Decimal | int | None = None
) -> Decimal | None:
    """Units taken per day, or ``None`` when it cannot be worked out.

    * ``PATTERN``: the sum of the pattern entries (each entry is already the
      quantity for its slot, so ``quantity`` is not used).
    * ``TIMES_PER_DAY``, ``FIXED_TIMES``: number of doses times ``quantity``.
    * ``INTERVAL``: 24 divided by N times ``quantity``, only when N divides 24.
    * ``AS_NEEDED``, ``UNKNOWN``: ``None``.
    """
    kind = spec.kind
    if kind is FrequencyKind.PATTERN:
        total = sum(spec.pattern, Decimal(0))
        return total if total > 0 else None
    if kind is FrequencyKind.TIMES_PER_DAY:
        doses = spec.doses_per_day
    elif kind is FrequencyKind.FIXED_TIMES:
        doses = len(spec.fixed_times)
    elif kind is FrequencyKind.INTERVAL:
        hours = spec.interval_hours
        doses = 24 // hours if hours and hours > 0 and 24 % hours == 0 else None
    else:
        return None
    per_dose = _per_dose_value(quantity)
    if not doses or doses < 0 or per_dose is None:
        return None
    return Decimal(doses) * per_dose
