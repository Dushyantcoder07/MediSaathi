"""Unit tests for app.regimen (task 2.1)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.regimen import (
    AS_NEEDED,
    UNKNOWN_DURATION,
    UNKNOWN_FREQUENCY,
    UNKNOWN_QUANTITY,
    Duration,
    FrequencyKind,
    FrequencySpec,
    MealRelation,
    Quantity,
    daily_units,
    format_frequency,
    make_fixed_times,
    make_interval,
    make_pattern,
    make_times_per_day,
    parse_dose_quantity,
    parse_duration,
    parse_frequency,
    parse_meal_relation,
)

D = Decimal

# Inputs that must never be understood by any parser.
JUNK = [None, "", "   ", "\n\t", "banana", "xyz 123 abc", "???", "-", "--", 42, 3.5, b"1-0-1", ["OD"]]


# ---------------------------------------------------------------------------
# parse_frequency
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1-0-1", (1, 0, 1)),
        ("1-1-1", (1, 1, 1)),
        ("1-1-1-1", (1, 1, 1, 1)),
        ("0-0-1", (0, 0, 1)),
        ("2-0-2", (2, 0, 2)),
        ("1 - 0 - 1", (1, 0, 1)),
        ("1–0–1", (1, 0, 1)),  # en dashes
        ("(1-0-1)", (1, 0, 1)),
        ("½-0-½", (D("0.5"), 0, D("0.5"))),
        ("1/2-0-1/2", (D("0.5"), 0, D("0.5"))),
        ("0.5-0-0.5", (D("0.5"), 0, D("0.5"))),
        ("१-०-१", (1, 0, 1)),  # Devanagari digits
    ],
)
def test_parse_frequency_patterns(text, expected):
    spec = parse_frequency(text)
    assert spec.kind is FrequencyKind.PATTERN
    assert spec.pattern == tuple(D(e) for e in expected)


@pytest.mark.parametrize("text", ["0-0-0", "1-0", "1-2", "1-0-1-0-1", "a-b-c", "1--1", "-1-0-1", "1-0-1x"])
def test_parse_frequency_bad_patterns_are_unknown(text):
    assert parse_frequency(text) == UNKNOWN_FREQUENCY


@pytest.mark.parametrize(
    "text, count",
    [
        ("OD", 1), ("od", 1), ("O.D.", 1), ("QD", 1), ("HS", 1), ("h.s.", 1),
        ("BD", 2), ("b.i.d.", 2), ("BID", 2),
        ("TDS", 3), ("t.d.s.", 3), ("TID", 3),
        ("QID", 4), ("q.i.d.", 4),
        ("once daily", 1), ("once a day", 1), ("daily", 1), ("every day", 1),
        ("twice daily", 2), ("Twice a day", 2), ("two times a day", 2), ("2 times a day", 2),
        ("2 times/day", 2), ("2x daily", 2), ("thrice a day", 3), ("three times daily", 3),
        ("4 times a day", 4), ("five times a day", 5), ("12 times a day", 12),
        # Hindi
        ("दिन में एक बार", 1), ("दिन में दो बार", 2), ("दिन में तीन बार", 3),
        ("दिन में चार बार", 4), ("दिन में 2 बार", 2), ("दिन में २ बार", 2),
        ("दो बार रोज", 2), ("रोज़ एक बार", 1), ("रोज एक बार", 1), ("प्रतिदिन", 1), ("रोजाना", 1),
    ],
)
def test_parse_frequency_times_per_day(text, count):
    assert parse_frequency(text) == make_times_per_day(count)


@pytest.mark.parametrize(
    "text, hours",
    [
        ("every 8 hours", 8), ("Every 6 hrs", 6), ("every 12 h", 12), ("every eight hours", 8),
        ("8 hourly", 8), ("8-hourly", 8), ("4 hrly", 4), ("q4h", 4), ("Q 6 H", 6), ("q8h.", 8), ("q 8 hrs", 8),
        ("every 5 hours", 5), ("every 24 hours", 24),
        ("हर 8 घंटे", 8), ("हर आठ घंटे", 8), ("हर 6 घंटे में", 6), ("8 घंटे के अंतराल पर", 8),
    ],
)
def test_parse_frequency_interval(text, hours):
    spec = parse_frequency(text)
    assert spec == make_interval(hours)
    assert spec.kind is FrequencyKind.INTERVAL


def test_interval_that_does_not_divide_24_has_no_doses_per_day():
    assert parse_frequency("every 5 hours").doses_per_day is None
    assert parse_frequency("every 8 hours").doses_per_day == 3


@pytest.mark.parametrize("text", ["every 0 hours", "every 25 hours", "every 48 hours", "every 4 to 6 hours", "every hour"])
def test_parse_frequency_bad_intervals_are_unknown(text):
    assert parse_frequency(text) == UNKNOWN_FREQUENCY


@pytest.mark.parametrize(
    "text, times",
    [
        ("at 8 AM and 8 PM", ("08:00", "20:00")),
        ("8am, 2pm and 9pm", ("08:00", "14:00", "21:00")),
        ("at 08:00 and 20:00", ("08:00", "20:00")),
        ("08:00, 20:00", ("08:00", "20:00")),
        ("8:30 a.m.", ("08:30",)),
        ("at 12 am", ("00:00",)),
        ("12 pm", ("12:00",)),
        ("at 8 am and at 8 pm", ("08:00", "20:00")),
        ("20:00 hrs", ("20:00",)),
        ("9 pm & 8 am", ("08:00", "21:00")),  # sorted
        ("8 am and 8 am", ("08:00",)),  # unique
        ("daily at 6:15 am", ("06:15",)),
    ],
)
def test_parse_frequency_fixed_times(text, times):
    spec = parse_frequency(text)
    assert spec.kind is FrequencyKind.FIXED_TIMES
    assert spec.fixed_times == times
    assert spec.doses_per_day == len(times)


@pytest.mark.parametrize("text", ["25:00", "8:75 am", "13 pm", "0 am", "8", "8 hours", "at noon", "8 am and later"])
def test_parse_frequency_bad_times_are_unknown(text):
    assert parse_frequency(text) == UNKNOWN_FREQUENCY


@pytest.mark.parametrize(
    "text",
    [
        "SOS", "sos", "S.O.S", "PRN", "prn", "as needed", "As required", "when needed",
        "only when needed", "if necessary", "SOS if fever", "1 tab SOS",
        "जरूरत पड़ने पर", "ज़रूरत पड़ने पर", "आवश्यकता होने पर", "आवश्यकतानुसार",
    ],
)
def test_parse_frequency_as_needed(text):
    assert parse_frequency(text) == AS_NEEDED


@pytest.mark.parametrize("text", JUNK + ["morning and night", "once", "0 times a day", "25 times a day", "weekly"])
def test_parse_frequency_unrecognised_is_unknown(text):
    spec = parse_frequency(text)
    assert spec == UNKNOWN_FREQUENCY
    assert spec.kind is FrequencyKind.UNKNOWN
    assert not spec.is_known


def test_parse_frequency_very_long_text_is_unknown():
    assert parse_frequency("1-0-1 " * 1000) == UNKNOWN_FREQUENCY


# ---------------------------------------------------------------------------
# format_frequency
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "spec, text",
    [
        (make_pattern([1, 0, 1]), "1-0-1"),
        (make_pattern([1, 1, 1, 1]), "1-1-1-1"),
        (make_pattern([D("0.5"), 0, D("0.5")]), "0.5-0-0.5"),
        (make_pattern([D("1.50"), 0, 2]), "1.5-0-2"),
        (make_times_per_day(1), "OD"),
        (make_times_per_day(2), "BD"),
        (make_times_per_day(3), "TDS"),
        (make_times_per_day(4), "QID"),
        (make_times_per_day(6), "6 times a day"),
        (make_interval(8), "every 8 hours"),
        (make_fixed_times(["20:00", "08:00"]), "at 08:00 and 20:00"),
        (make_fixed_times(["08:00"]), "at 08:00"),
        (make_fixed_times(["08:00", "14:00", "21:00"]), "at 08:00, 14:00 and 21:00"),
        (AS_NEEDED, "SOS"),
        (UNKNOWN_FREQUENCY, ""),
    ],
)
def test_format_frequency_examples(spec, text):
    assert format_frequency(spec) == text


def _canonical_specs():
    nice = st.sampled_from([D(0), D(1), D(2), D("0.5"), D("1.5"), D("0.25")])
    patterns = (
        st.lists(nice, min_size=3, max_size=4)
        .filter(lambda xs: any(x > 0 for x in xs))
        .map(make_pattern)
    )
    counts = st.integers(1, 24).map(make_times_per_day)
    intervals = st.integers(1, 24).map(make_interval)
    clock = st.tuples(st.integers(0, 23), st.integers(0, 59)).map(lambda t: f"{t[0]:02d}:{t[1]:02d}")
    fixed = st.lists(clock, min_size=1, max_size=6).map(make_fixed_times)
    return st.one_of(patterns, counts, intervals, fixed, st.just(AS_NEEDED), st.just(UNKNOWN_FREQUENCY))


@settings(max_examples=200)
@given(_canonical_specs())
def test_format_then_parse_round_trips_for_canonical_specs(spec):
    assert parse_frequency(format_frequency(spec)) == spec


@pytest.mark.parametrize("text", ["1-0-1", "HS", "every 5 hours", "1/3-0-1/3", "at 8 AM and 8 PM", "दिन में दो बार", "SOS"])
def test_parse_output_is_a_fixed_point_of_format_and_parse(text):
    spec = parse_frequency(text)
    assert parse_frequency(format_frequency(spec)) == spec


# ---------------------------------------------------------------------------
# daily_units
# ---------------------------------------------------------------------------


def test_daily_units_pattern_is_the_sum_of_entries():
    assert daily_units(parse_frequency("1-0-1"), None) == D(2)
    assert daily_units(parse_frequency("1-1-1-1"), parse_dose_quantity("1")) == D(4)
    assert daily_units(parse_frequency("½-0-½"), None) == D(1)
    assert daily_units(parse_frequency("2-0-1"), D(9)) == D(3)  # quantity not used for patterns


def test_daily_units_times_per_day_multiplies_by_quantity():
    assert daily_units(parse_frequency("BD"), parse_dose_quantity("1")) == D(2)
    assert daily_units(parse_frequency("TDS"), parse_dose_quantity("2 tabs")) == D(6)
    assert daily_units(parse_frequency("twice daily"), parse_dose_quantity("5 ml")) == D(10)
    assert daily_units(parse_frequency("OD"), parse_dose_quantity("½")) == D("0.5")
    assert daily_units(parse_frequency("QID"), D(1)) == D(4)
    assert daily_units(parse_frequency("QID"), 2) == D(8)


def test_daily_units_fixed_times_counts_the_times():
    spec = parse_frequency("at 8 AM and 8 PM")
    assert daily_units(spec, parse_dose_quantity("1 tab")) == D(2)


def test_daily_units_interval_only_when_24_divides_evenly():
    one = parse_dose_quantity("1")
    assert daily_units(parse_frequency("every 8 hours"), one) == D(3)
    assert daily_units(parse_frequency("every 12 hours"), parse_dose_quantity("2")) == D(4)
    assert daily_units(parse_frequency("every 24 hours"), one) == D(1)
    assert daily_units(parse_frequency("every 5 hours"), one) is None
    assert daily_units(parse_frequency("every 7 hours"), one) is None


def test_daily_units_none_when_something_is_missing():
    assert daily_units(parse_frequency("BD"), None) is None
    assert daily_units(parse_frequency("BD"), UNKNOWN_QUANTITY) is None
    assert daily_units(parse_frequency("every 8 hours"), UNKNOWN_QUANTITY) is None
    assert daily_units(AS_NEEDED, parse_dose_quantity("1")) is None
    assert daily_units(UNKNOWN_FREQUENCY, parse_dose_quantity("1")) is None
    assert daily_units(make_pattern([0, 0, 0]), None) is None


# ---------------------------------------------------------------------------
# parse_dose_quantity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, value, unit",
    [
        ("1", 1, None),
        ("2", 2, None),
        ("½", D("0.5"), None),
        ("1/2", D("0.5"), None),
        ("0.5", D("0.5"), None),
        (".5", D("0.5"), None),
        ("¼", D("0.25"), None),
        ("1 1/2", D("1.5"), None),
        ("1½", D("1.5"), None),
        ("2 tabs", 2, "tablet"),
        ("2 TABS.", 2, "tablet"),
        ("1 tablet", 1, "tablet"),
        ("½ tab", D("0.5"), "tablet"),
        ("1/2 tablet", D("0.5"), "tablet"),
        ("1 cap", 1, "capsule"),
        ("2 capsules", 2, "capsule"),
        ("5 ml", 5, "ml"),
        ("5ml", 5, "ml"),
        ("2.5 ML", D("2.5"), "ml"),
        ("10 drops", 10, "drop"),
        ("2 puffs", 2, "puff"),
        ("1 tsp", 1, "teaspoon"),
        ("1 tbsp", 1, "tablespoon"),
        ("1 sachet", 1, "sachet"),
        ("10 units", 10, "unit"),
        ("500 mg", 500, "mg"),
        ("1 g", 1, "g"),
        ("one tablet", 1, "tablet"),
        ("two tabs", 2, "tablet"),
        ("half tablet", D("0.5"), "tablet"),
        ("half a tablet", D("0.5"), "tablet"),
        ("१", 1, None),  # Devanagari digit
    ],
)
def test_parse_dose_quantity_examples(text, value, unit):
    q = parse_dose_quantity(text)
    assert q == Quantity(D(value), unit)
    assert q.is_known


def test_parse_dose_quantity_uses_decimal():
    q = parse_dose_quantity("0.1")
    assert isinstance(q.value, Decimal)
    assert q.value == D("0.1")  # exact, not a binary float


@pytest.mark.parametrize(
    "text",
    JUNK + ["0", "0 tabs", "1/0", "1-2 tabs", "1 to 2 tabs", "2 scoops", "abc", "tab", "1 a day", "1 2 tabs", "-1"],
)
def test_parse_dose_quantity_unrecognised_is_unknown(text):
    q = parse_dose_quantity(text)
    assert q == UNKNOWN_QUANTITY
    assert q.value is None and not q.is_known


# ---------------------------------------------------------------------------
# parse_duration
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, days",
    [
        ("5 days", 5), ("1 day", 1), ("5 DAYS", 5), ("5d", 5), ("x 5 days", 5), ("for 7 days", 7),
        ("5 days only", 5), ("five days", 5), ("10 days course", 10),
        ("1 week", 7), ("2 weeks", 14), ("2wks", 14), ("two weeks", 14),
        ("1 month", 30), ("3 months", 90), ("6 mths", 180),
        ("5 दिन", 5), ("२ हफ्ते", 14), ("1 महीना", 30), ("दो माह", 60),
    ],
)
def test_parse_duration_days(text, days):
    assert parse_duration(text) == Duration(days=days)


@pytest.mark.parametrize(
    "text",
    ["ongoing", "Ongoing", "continue", "continuous", "long term", "long-term", "lifelong", "until further notice", "continue until further notice", "लगातार", "जारी रखें"],
)
def test_parse_duration_ongoing(text):
    d = parse_duration(text)
    assert d == Duration(ongoing=True)
    assert d.days is None and d.is_known


@pytest.mark.parametrize(
    "text",
    JUNK + ["0 days", "5-7 days", "5 to 7 days", "5", "days", "soon", "discontinue after 5 days", "do not continue", "1 year"],
)
def test_parse_duration_unrecognised_is_unknown(text):
    d = parse_duration(text)
    assert d == UNKNOWN_DURATION
    assert not d.is_known


# ---------------------------------------------------------------------------
# parse_meal_relation
# ---------------------------------------------------------------------------

B, A, W, E, N, X, U = (
    MealRelation.BEFORE_FOOD,
    MealRelation.AFTER_FOOD,
    MealRelation.WITH_FOOD,
    MealRelation.EMPTY_STOMACH,
    MealRelation.AT_BEDTIME,
    MealRelation.NO_FOOD_RESTRICTION,
    MealRelation.UNSPECIFIED,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("before food", B), ("Before meals", B), ("before breakfast", B), ("AC", B), ("a.c.", B),
        ("30 minutes before food", B), ("half an hour before meals", B), ("before a meal", B),
        ("after food", A), ("After meals", A), ("after dinner", A), ("PC", A), ("p.c.", A),
        ("after your meal", A), ("take after food with water", A),
        ("with food", W), ("With meals", W), ("during meals", W), ("along with food", W),
        ("empty stomach", E), ("on an empty stomach", E), ("khali pet", E),
        ("empty stomach, 1 hour before food", E),
        ("at bedtime", N), ("bedtime", N), ("HS", N), ("h.s.", N), ("before sleeping", N),
        ("before going to bed", N),
        ("with or without food", X), ("irrespective of food", X), ("regardless of meals", X),
        ("no food restriction", X),
        # Hindi
        ("खाना खाने से पहले", B), ("खाना खाने के बाद", A), ("खाने के साथ", W), ("सोने से पहले", N),
        ("खाली पेट", E), ("भोजन के बाद", A),
    ],
)
def test_parse_meal_relation_examples(text, expected):
    assert parse_meal_relation(text) is expected


@pytest.mark.parametrize(
    "text",
    JUNK + ["space", "pace", "disc", "with plenty of water", "with milk", "morning", "before or after food",
            "after food, before sleeping", "खाने से पहले या खाने के बाद"],
)
def test_parse_meal_relation_unrecognised_or_conflicting_is_unspecified(text):
    assert parse_meal_relation(text) is U


# ---------------------------------------------------------------------------
# Shared behaviour
# ---------------------------------------------------------------------------


def test_results_are_frozen_and_hashable():
    spec = parse_frequency("1-0-1")
    with pytest.raises(FrozenInstanceError):
        spec.kind = FrequencyKind.UNKNOWN  # type: ignore[misc]
    assert len({spec, parse_frequency("1-0-1"), parse_frequency("OD")}) == 2
    assert {parse_dose_quantity("2 tabs"), parse_duration("5 days")}


def test_enum_values_match_the_glossary():
    assert {m.value for m in MealRelation} == {
        "Before_Food", "After_Food", "With_Food", "Empty_Stomach",
        "At_Bedtime", "No_Food_Restriction", "Unspecified",
    }
    assert {k.value for k in FrequencyKind} == {
        "pattern", "times_per_day", "fixed_times", "interval", "as_needed", "unknown",
    }


@settings(max_examples=200)
@given(st.one_of(st.none(), st.text(max_size=80), st.text(alphabet="0123456789-/. :½amp,hrsODBTQIS", max_size=40)))
def test_parsers_never_raise_on_any_text(text):
    spec = parse_frequency(text)
    assert isinstance(spec, FrequencySpec)
    parse_frequency(format_frequency(spec))
    assert isinstance(parse_dose_quantity(text), Quantity)
    assert isinstance(parse_duration(text), Duration)
    assert isinstance(parse_meal_relation(text), MealRelation)
    daily_units(spec, parse_dose_quantity(text))
