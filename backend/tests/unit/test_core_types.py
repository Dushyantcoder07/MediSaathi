"""Tests for the frozen data classes of the pure cores (knowledge, safety, scheduling)."""

import dataclasses
import itertools
from decimal import Decimal

import pytest

from app.frozen import pairs_to_dict, to_pairs
from app.knowledge.types import (
    ConditionRule,
    DoseLimitRule,
    IngredientInfo,
    InteractionRule,
    KnowledgeSnapshot,
    MonitoringRule,
    RuleRef,
    SeparationRule,
)
from app.safety.types import (
    AnalysisResult,
    Coverage,
    Explanation,
    Finding,
    FindingType,
    IngredientFact,
    Indicator,
    MedicineFacts,
    PatientFacts,
    Severity,
    indicator_of,
)
from app.scheduling.types import (
    Assumption,
    Basis,
    ConflictType,
    DoseEntry,
    RegimenFacts,
    RoutineTimes,
    ScheduleConflict,
    ScheduleResult,
    Slot,
    UnscheduledItem,
)

# ---------------------------------------------------------------------------
# Builders: each call returns a new, equal instance made from equal values.
# ---------------------------------------------------------------------------


def make_rule_ref():
    return RuleRef(kind="ingredient", ref="ING-1")


def make_ingredient_info():
    return IngredientInfo(
        id="ING-1",
        canonical_name="paracetamol",
        synonyms=("acetaminophen",),
        classes=("analgesic",),
        narrow_window=False,
        source="test source",
    )


def make_interaction_rule():
    return InteractionRule(
        id="rule-1",
        a=RuleRef("ingredient", "ING-1"),
        b=RuleRef("class", "anticoagulant"),
        severity="high",
        explanation_en="text",
        explanation_hi=None,
        source="test source",
    )


def make_dose_limit_rule():
    return DoseLimitRule(
        id="dl-1",
        ingredient_id="ING-1",
        age_min=18,
        age_max=None,
        max_daily_amount=Decimal("4000"),
        unit="mg",
        source="test source",
    )


def make_monitoring_rule():
    return MonitoringRule(
        id="mon-1",
        ingredient_id="ING-2",
        guidance_en="blood test",
        guidance_hi=None,
        keywords=("inr", "blood test"),
        source="test source",
    )


def make_condition_rule():
    return ConditionRule(
        id="cond-1",
        a=RuleRef("class", "nsaid"),
        condition_terms=("asthma",),
        severity="caution",
        explanation_en="text",
        explanation_hi="पाठ",
        source="test source",
    )


def make_separation_rule():
    return SeparationRule(
        id="sep-1",
        a_ref="ING-1",
        b_ref="ING-2",
        min_gap_minutes=120,
        explanation_en="text",
        source="test source",
    )


def make_snapshot():
    return KnowledgeSnapshot(
        ingredients=(make_ingredient_info(),),
        interaction_rules=(make_interaction_rule(),),
        dose_limits=(make_dose_limit_rule(),),
        monitoring_rules=(make_monitoring_rule(),),
        condition_rules=(make_condition_rule(),),
        separation_rules=(make_separation_rule(),),
        dataset_label="Demo v1 – demonstration data",
    )


def make_patient():
    return PatientFacts(
        age=70,
        weight_kg=Decimal("60.5"),
        allergies_norm=("penicillin",),
        conditions_norm=("asthma",),
    )


def make_ingredient_fact():
    return IngredientFact(
        canonical_id="ING-1",
        name_norm="paracetamol",
        strength_value=Decimal("650"),
        strength_unit="mg",
        basis="per_unit",
        provenance="Knowledge_Base",
    )


def make_medicine():
    return MedicineFacts(
        id=1,
        display_name="Dolo 650",
        brand_norm="dolo 650",
        prescription_id=10,
        doctor="Dr. A",
        kb_medicine_id=5,
        ingredients=(make_ingredient_fact(),),
        daily_units=Decimal("2"),
        dose_unit="tablet",
        frequency_kind="pattern",
        duration_known=True,
        strength_text="650 mg",
        rx_strength_text="650 mg",
        rx_ingredient_text=None,
        monitoring_note=None,
        special_instructions=None,
        unidentified=False,
    )


def make_explanation():
    return Explanation(en="text", hi=None)


def make_finding():
    return Finding(
        id="abc",
        inputs_hash="def",
        type=FindingType.INTERACTION,
        severity=Severity.HIGH,
        verification_required=True,
        indicator=Indicator.HIGH_PRIORITY,
        medicine_ids=(1, 2),
        ingredient="paracetamol",
        message_key="finding.interaction.title",
        params=to_pairs({"a": "x", "b": 2}),
        explanation=make_explanation(),
        source="test source",
        dataset_label="Demo v1 – demonstration data",
        details=to_pairs({"limit": Decimal("4000")}),
    )


def make_coverage():
    return Coverage(
        ingredients_without_dose_limit=("ING-2",),
        ingredients_without_interaction_rules=("ING-3",),
    )


def make_analysis_result():
    return AnalysisResult(
        findings=(make_finding(),),
        coverage=make_coverage(),
        unchecked_allergies=("dust",),
    )


def make_routine():
    return RoutineTimes(wake=420, sleep=60, breakfast=480, lunch=780, dinner=1200)


def make_regimen():
    return RegimenFacts(
        medicine_id=1,
        display_name="Dolo 650",
        frequency=("pattern", (1, 0, 1)),
        quantity=("1", "tablet"),
        meal_relation="after_food",
        ingredients_canonical=("ING-1",),
    )


def make_dose_entry():
    return DoseEntry(
        medicine_id=1,
        clock_time=510,
        slot=Slot.AFTER_BREAKFAST,
        basis=Basis.MEAL_RULE,
        assumed=False,
        dose_text="1 tablet",
        meal_relation="after_food",
    )


def make_conflict():
    return ScheduleConflict(
        id="c1",
        inputs_hash="h1",
        type=ConflictType.OUTSIDE_WAKING_PERIOD,
        medicine_ids=(1,),
        message_key="conflict.outside_waking_period",
        params=to_pairs({"time": 30}),
    )


def make_unscheduled():
    return UnscheduledItem(medicine_id=3, reason_key="unscheduled.unknown_frequency")


def make_assumption():
    return Assumption(message_key="assumption.first_dose_at_wake", medicine_id=1)


def make_schedule_result():
    return ScheduleResult(
        entries=(make_dose_entry(),),
        conflicts=(make_conflict(),),
        unscheduled=(make_unscheduled(),),
        as_needed=(4,),
        assumptions=(make_assumption(),),
    )


BUILDERS = [
    make_rule_ref,
    make_ingredient_info,
    make_interaction_rule,
    make_dose_limit_rule,
    make_monitoring_rule,
    make_condition_rule,
    make_separation_rule,
    make_snapshot,
    make_patient,
    make_ingredient_fact,
    make_medicine,
    make_explanation,
    make_finding,
    make_coverage,
    make_analysis_result,
    make_routine,
    make_regimen,
    make_dose_entry,
    make_conflict,
    make_unscheduled,
    make_assumption,
    make_schedule_result,
]


@pytest.mark.parametrize("builder", BUILDERS, ids=lambda b: b.__name__)
class TestEveryDataClass:
    def test_is_a_frozen_dataclass(self, builder):
        obj = builder()
        assert dataclasses.is_dataclass(obj)
        first_field = dataclasses.fields(obj)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(obj, first_field, "changed")

    def test_cannot_add_attributes(self, builder):
        with pytest.raises(dataclasses.FrozenInstanceError):
            builder().extra = 1

    def test_is_hashable(self, builder):
        obj = builder()
        assert isinstance(hash(obj), int)
        assert len({obj, builder()}) == 1

    def test_equal_when_built_from_equal_values(self, builder):
        a, b = builder(), builder()
        assert a == b
        assert hash(a) == hash(b)

    def test_differs_when_a_value_differs(self, builder):
        obj = builder()
        for f in dataclasses.fields(obj):
            value = getattr(obj, f.name)
            if type(value) is str:
                changed = dataclasses.replace(obj, **{f.name: value + "x"})
            elif type(value) is int:
                changed = dataclasses.replace(obj, **{f.name: value + 1})
            elif type(value) is tuple and value:
                changed = dataclasses.replace(obj, **{f.name: value + value})
            else:
                continue
            assert changed != obj
            return
        pytest.fail("no str, int, or non-empty tuple field to vary")


# ---------------------------------------------------------------------------
# Specific behaviour
# ---------------------------------------------------------------------------


def test_no_dataclass_field_holds_a_list_or_dict():
    for builder in BUILDERS:
        obj = builder()
        for f in dataclasses.fields(obj):
            assert not isinstance(getattr(obj, f.name), (list, dict, set)), (
                f"{type(obj).__name__}.{f.name}"
            )


def test_decimal_values_with_different_scale_are_equal_and_hash_equal():
    a = dataclasses.replace(make_ingredient_fact(), strength_value=Decimal("650"))
    b = dataclasses.replace(make_ingredient_fact(), strength_value=Decimal("650.00"))
    assert a == b
    assert hash(a) == hash(b)


def test_slot_enum_is_in_timeline_order():
    assert [s.value for s in Slot] == [
        "early_morning",
        "before_breakfast",
        "after_breakfast",
        "afternoon",
        "before_dinner",
        "after_dinner",
        "bedtime",
    ]


def test_basis_values_match_the_design():
    assert {b.value for b in Basis} == {
        "explicit_time",
        "meal_rule",
        "interval",
        "assumed_mapping",
    }


def test_defaults_give_empty_results():
    assert ScheduleResult() == ScheduleResult(entries=(), conflicts=(), unscheduled=(), as_needed=(), assumptions=())
    assert AnalysisResult(findings=()).coverage == Coverage()
    assert KnowledgeSnapshot().dataset_label == ""
    assert hash(ScheduleResult()) == hash(ScheduleResult())


def test_to_pairs_sorts_by_key_and_ignores_insertion_order():
    one = to_pairs({"b": 2, "a": 1})
    two = to_pairs({"a": 1, "b": 2})
    assert one == two == (("a", 1), ("b", 2))
    assert hash(one) == hash(two)
    assert pairs_to_dict(one) == {"a": 1, "b": 2}


def test_to_pairs_rejects_unhashable_values():
    with pytest.raises(TypeError):
        to_pairs({"a": [1, 2]})


# ---------------------------------------------------------------------------
# indicator_of
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("severity", "verification_required", "expected"),
    [
        (Severity.INFORMATION, False, Indicator.INFORMATION),
        (Severity.INFORMATION, True, Indicator.VERIFICATION_REQUIRED),
        (Severity.CAUTION, False, Indicator.CAUTION),
        (Severity.CAUTION, True, Indicator.VERIFICATION_REQUIRED),
        (Severity.HIGH, False, Indicator.HIGH_PRIORITY),
        (Severity.HIGH, True, Indicator.HIGH_PRIORITY),
    ],
)
def test_indicator_of_all_combinations(severity, verification_required, expected):
    assert indicator_of(severity, verification_required) is expected


def test_indicator_of_always_returns_one_of_four_indicators():
    results = {
        indicator_of(s, v) for s, v in itertools.product(Severity, (False, True))
    }
    assert results == set(Indicator)
    assert len(Indicator) == 4
