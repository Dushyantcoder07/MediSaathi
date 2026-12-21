"""Tests for the knowledge base ORM models: tables, stored values, and delete cascades.

All names and numbers here are made-up test data, not medical facts.
"""

from decimal import Decimal

import pytest
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, init_db, make_engine
from app.models import (
    KbConditionRule,
    KbDataset,
    KbDoseLimitRule,
    KbIngredient,
    KbInteractionRule,
    KbMedicine,
    KbMedicineIngredient,
    KbMonitoringRule,
    KbSeparationRule,
)

KB_TABLES = {
    "kb_dataset",
    "kb_ingredient",
    "kb_medicine",
    "kb_medicine_ingredient",
    "kb_interaction_rule",
    "kb_dose_limit_rule",
    "kb_monitoring_rule",
    "kb_condition_rule",
    "kb_separation_rule",
}
SRC = "Example source, test data"


@pytest.fixture
def engine():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    yield engine
    engine.dispose()


def _count(session: Session, table_name: str) -> int:
    table = Base.metadata.tables[table_name]
    return session.execute(select(func.count()).select_from(table)).scalar_one()


def _seed(session: Session) -> int:
    """Insert a small dataset. Returns the id of the combination medicine."""
    session.add(
        KbDataset(
            name="Test dataset",
            version="0.1",
            label="Test dataset v0.1 – demonstration data",
        )
    )
    session.add_all(
        [
            KbIngredient(
                id="ING-0001",
                canonical_name="alphamol",
                synonyms=["alpha-mol", "alphamolum"],
                classes=["analgesic"],
                source=SRC,
            ),
            KbIngredient(
                id="ING-0002",
                canonical_name="betacaine",
                classes=["anticoagulant"],
                narrow_window=True,
                source=SRC,
                review_status="reviewed",
            ),
            KbIngredient(id="ING-0003", canonical_name="gammavir", source=SRC),
        ]
    )
    session.flush()

    combo = KbMedicine(
        brand_name="ComboTab",
        manufacturer="Example Pharma",
        generic_name="alphamol + betacaine",
        dosage_form="tablet",
        therapeutic_class="test class",
        indication_text="Used for testing.",
        indication_source=SRC,
        warnings=["Take with water."],
        source=SRC,
    )
    session.add(combo)
    session.flush()
    session.add_all(
        [
            KbMedicineIngredient(
                medicine_id=combo.id,
                ingredient_id="ING-0001",
                strength_value=Decimal("500"),
                strength_unit="mg",
                strength_basis="per_unit",
            ),
            KbMedicineIngredient(
                medicine_id=combo.id,
                ingredient_id="ING-0002",
                strength_value=Decimal("12.5"),
                strength_unit="mg",
                strength_basis="per_unit",
            ),
        ]
    )

    session.add_all(
        [
            KbInteractionRule(
                id="rule-int-001",
                a_kind="ingredient",
                a_ref="ING-0001",
                b_kind="class",
                b_ref="anticoagulant",
                severity="high",
                source_severity_label="major (test)",
                explanation_en="Test interaction text.",
                source=SRC,
            ),
            KbDoseLimitRule(
                id="rule-dose-001",
                ingredient_id="ING-0001",
                age_min=12,
                age_max=64,
                max_daily_amount=Decimal("4000"),
                unit="mg",
                note="Adult band",
                source=SRC,
            ),
            KbDoseLimitRule(
                id="rule-dose-002",
                ingredient_id="ING-0001",
                age_min=65,
                age_max=None,
                max_daily_amount=Decimal("3000"),
                unit="mg",
                source=SRC,
            ),
            KbMonitoringRule(
                id="rule-mon-001",
                ingredient_id="ING-0002",
                guidance_en="Regular blood tests are needed.",
                keywords=["blood test", "INR"],
                source=SRC,
            ),
            KbConditionRule(
                id="rule-cond-001",
                a_kind="ingredient",
                a_ref="ING-0001",
                condition_terms=["liver disease", "hepatic"],
                severity="caution",
                explanation_en="Test condition caution.",
                explanation_hi="टेस्ट",
                source=SRC,
            ),
            KbSeparationRule(
                id="rule-sep-001",
                a_ref="ING-0001",
                b_ref="ING-0003",
                min_gap_minutes=120,
                explanation_en="Keep the doses apart.",
                source=SRC,
            ),
        ]
    )
    session.commit()
    return combo.id


def test_all_nine_knowledge_base_tables_exist(engine):
    assert len(KB_TABLES) == 9
    assert KB_TABLES <= set(inspect(engine).get_table_names())


def test_stored_records_read_back_with_all_values(engine):
    with Session(engine) as session:
        medicine_id = _seed(session)

    with Session(engine) as session:
        dataset = session.execute(select(KbDataset)).scalar_one()
        assert dataset.label.endswith("demonstration data")
        assert dataset.is_demonstration is True
        assert dataset.loaded_at is not None

        alphamol = session.get(KbIngredient, "ING-0001")
        assert alphamol.synonyms == ["alpha-mol", "alphamolum"]
        assert alphamol.classes == ["analgesic"]
        assert alphamol.narrow_window is False
        assert alphamol.review_status == "demonstration_unreviewed"
        betacaine = session.get(KbIngredient, "ING-0002")
        assert betacaine.narrow_window is True
        assert betacaine.review_status == "reviewed"
        assert betacaine.synonyms == []

        # A combination medicine is one row with two ingredient links, each with its strength.
        combo = session.get(KbMedicine, medicine_id)
        assert combo.brand_name == "ComboTab"
        assert combo.warnings == ["Take with water."]
        assert combo.indication_source == SRC
        strengths = {i.ingredient_id: (i.strength_value, i.strength_unit, i.strength_basis)
                     for i in combo.ingredients}
        assert strengths == {
            "ING-0001": (Decimal("500"), "mg", "per_unit"),
            "ING-0002": (Decimal("12.5"), "mg", "per_unit"),
        }

        interaction = session.get(KbInteractionRule, "rule-int-001")
        assert (interaction.a_kind, interaction.a_ref) == ("ingredient", "ING-0001")
        assert (interaction.b_kind, interaction.b_ref) == ("class", "anticoagulant")
        assert interaction.severity == "high"
        assert interaction.explanation_hi is None

        limits = session.execute(
            select(KbDoseLimitRule).order_by(KbDoseLimitRule.age_min)
        ).scalars().all()
        assert [(r.age_min, r.age_max, r.max_daily_amount, r.unit) for r in limits] == [
            (12, 64, Decimal("4000"), "mg"),
            (65, None, Decimal("3000"), "mg"),
        ]

        monitoring = session.get(KbMonitoringRule, "rule-mon-001")
        assert monitoring.keywords == ["blood test", "INR"]
        assert monitoring.ingredient_id == "ING-0002"

        condition = session.get(KbConditionRule, "rule-cond-001")
        assert condition.condition_terms == ["liver disease", "hepatic"]
        assert condition.explanation_hi == "टेस्ट"

        separation = session.get(KbSeparationRule, "rule-sep-001")
        assert separation.min_gap_minutes == 120
        assert (separation.a_ref, separation.b_ref) == ("ING-0001", "ING-0003")

        # Every record and rule keeps its source and review status (requirement 6.3).
        for model in (
            KbIngredient,
            KbMedicine,
            KbInteractionRule,
            KbDoseLimitRule,
            KbMonitoringRule,
            KbConditionRule,
            KbSeparationRule,
        ):
            for row in session.execute(select(model)).scalars():
                assert row.source == SRC
                assert row.review_status


@pytest.mark.parametrize("mode", ["orm_unloaded", "orm_loaded", "sql_delete"])
def test_deleting_a_medicine_removes_its_link_rows_only(engine, mode):
    with Session(engine) as session:
        medicine_id = _seed(session)
        other = KbMedicine(brand_name="SoloTab", source=SRC)
        session.add(other)
        session.flush()
        session.add(KbMedicineIngredient(medicine_id=other.id, ingredient_id="ING-0003"))
        session.commit()
        assert _count(session, "kb_medicine_ingredient") == 3

    with Session(engine) as session:
        if mode == "sql_delete":
            session.execute(delete(KbMedicine).where(KbMedicine.id == medicine_id))
        else:
            medicine = session.get(KbMedicine, medicine_id)
            if mode == "orm_loaded":
                assert len(medicine.ingredients) == 2
            session.delete(medicine)
        session.commit()

    with Session(engine) as session:
        assert session.get(KbMedicine, medicine_id) is None
        links = session.execute(select(KbMedicineIngredient)).scalars().all()
        assert [(link.ingredient_id) for link in links] == ["ING-0003"]
        # The ingredients themselves stay.
        assert _count(session, "kb_ingredient") == 3


def test_deleting_an_ingredient_removes_its_links_and_rules(engine):
    with Session(engine) as session:
        _seed(session)

    with Session(engine) as session:
        session.execute(delete(KbIngredient).where(KbIngredient.id == "ING-0001"))
        session.commit()

    with Session(engine) as session:
        assert _count(session, "kb_ingredient") == 2
        # The combination medicine keeps its link to the other ingredient.
        assert [
            link.ingredient_id for link in session.execute(select(KbMedicineIngredient)).scalars()
        ] == ["ING-0002"]
        assert _count(session, "kb_dose_limit_rule") == 0
        # The monitoring rule belongs to a different ingredient and stays.
        assert _count(session, "kb_monitoring_rule") == 1
        assert _count(session, "kb_medicine") == 1


def test_database_rejects_missing_source_bad_severity_and_bad_basis(engine):
    with Session(engine) as session:
        _seed(session)

    bad_rows = [
        # No source citation.
        KbIngredient(id="ING-9001", canonical_name="nosource"),
        # Severity not in the allowed set.
        KbInteractionRule(
            id="rule-bad-1",
            a_kind="ingredient",
            a_ref="ING-0001",
            b_kind="ingredient",
            b_ref="ING-0003",
            severity="severe",
            explanation_en="x",
            source=SRC,
        ),
        # Reference kind not in the allowed set.
        KbConditionRule(
            id="rule-bad-2",
            a_kind="brand",
            a_ref="x",
            severity="caution",
            explanation_en="x",
            source=SRC,
        ),
        # Strength basis not in the allowed set.
        KbMedicineIngredient(
            medicine_id=1, ingredient_id="ING-0003", strength_basis="per_litre"
        ),
        # Link to an ingredient that does not exist.
        KbDoseLimitRule(
            id="rule-bad-3",
            ingredient_id="ING-MISSING",
            max_daily_amount=Decimal("1"),
            unit="mg",
            source=SRC,
        ),
    ]
    for row in bad_rows:
        with Session(engine) as session:
            session.add(row)
            with pytest.raises(IntegrityError):
                session.commit()
