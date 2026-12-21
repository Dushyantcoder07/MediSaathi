"""Immutable knowledge snapshot used by the pure safety and scheduling cores.

These are plain data classes with no database access. The knowledge service builds a
``KnowledgeSnapshot`` from the ORM rows and hands it to the cores. Ingredient IDs are
strings (for example ``"ING-0001"``), matching the seed files. Severity is one of the
strings ``"information"``, ``"caution"``, ``"high"``; the safety package converts it to
its own ``Severity`` enum, so this module imports nothing from other app packages.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

RefKind = Literal["ingredient", "class"]
RuleSeverity = Literal["information", "caution", "high"]


@dataclass(frozen=True)
class RuleRef:
    """Reference from a rule to one canonical ingredient or one ingredient class."""

    kind: RefKind
    ref: str


@dataclass(frozen=True)
class IngredientInfo:
    """A canonical active ingredient with its synonyms and classes."""

    id: str
    canonical_name: str
    synonyms: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    narrow_window: bool = False
    source: str = ""
    review_status: str = ""


@dataclass(frozen=True)
class InteractionRule:
    id: str
    a: RuleRef
    b: RuleRef
    severity: RuleSeverity
    explanation_en: str
    explanation_hi: str | None
    source: str
    source_severity_label: str = ""
    review_status: str = ""


@dataclass(frozen=True)
class DoseLimitRule:
    """Maximum daily amount of one ingredient for an age band (bounds are inclusive)."""

    id: str
    ingredient_id: str
    age_min: int | None
    age_max: int | None
    max_daily_amount: Decimal
    unit: str
    source: str
    note: str = ""
    review_status: str = ""


@dataclass(frozen=True)
class MonitoringRule:
    id: str
    ingredient_id: str
    guidance_en: str
    guidance_hi: str | None
    keywords: tuple[str, ...]
    source: str
    review_status: str = ""


@dataclass(frozen=True)
class ConditionRule:
    """Caution that links an ingredient or class to a patient condition."""

    id: str
    a: RuleRef
    condition_terms: tuple[str, ...]
    severity: RuleSeverity
    explanation_en: str
    explanation_hi: str | None
    source: str
    review_status: str = ""


@dataclass(frozen=True)
class SeparationRule:
    """Minimum gap in minutes between doses of two ingredients (ingredient IDs)."""

    id: str
    a_ref: str
    b_ref: str
    min_gap_minutes: int
    explanation_en: str
    source: str
    review_status: str = ""


@dataclass(frozen=True)
class KnowledgeSnapshot:
    """All rules and ingredients the cores need, plus the label shown with findings."""

    ingredients: tuple[IngredientInfo, ...] = ()
    interaction_rules: tuple[InteractionRule, ...] = ()
    dose_limits: tuple[DoseLimitRule, ...] = ()
    monitoring_rules: tuple[MonitoringRule, ...] = ()
    condition_rules: tuple[ConditionRule, ...] = ()
    separation_rules: tuple[SeparationRule, ...] = ()
    dataset_label: str = ""
