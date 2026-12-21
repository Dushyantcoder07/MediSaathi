"""Medicine Knowledge Base tables, seeded from the Demonstration_Dataset files.

Key choices:
- ``kb_ingredient`` and every rule table use string primary keys that come straight from the
  seed files (for example ``"ING-0001"`` and ``"rule-int-001"``), so reloading the same files
  gives the same keys. These match the string IDs in ``app.knowledge.types``.
- ``kb_medicine`` uses an integer primary key. The existing ``confirmed_medicine.kb_medicine_id``
  column is an integer, so the two line up without a type change. The seed loader may set
  ``id`` explicitly or let it auto-increment.
- Every record and rule carries a ``source`` citation and a ``review_status`` (requirement 6.3).
  The columns are NOT NULL; the seed loader also rejects records where they are empty.
- Interaction and condition rules point at an ingredient or an ingredient class with a
  ``kind`` column (``ingredient`` or ``class``) plus a ``ref`` column. A class has no row of its
  own, so these two refs are plain text and carry no foreign key. The seed loader checks
  that ingredient refs exist.
- Dose-limit and monitoring rules have a real foreign key to ``kb_ingredient`` and are removed
  with it. Medicine to ingredient links are removed with either parent.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utcnow


class SourcedMixin:
    """Source citation and review status that every knowledge record must carry."""

    source: Mapped[str] = mapped_column(Text)  # citation text or URL
    review_status: Mapped[str] = mapped_column(
        String(40), default="demonstration_unreviewed"
    )  # demonstration_unreviewed | reviewed


class KbDataset(Base):
    __tablename__ = "kb_dataset"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(50))
    label: Mapped[str] = mapped_column(Text)  # Dataset_Label, e.g. "<name> v<version> – demonstration data"
    is_demonstration: Mapped[bool] = mapped_column(Boolean, default=True)
    loaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class KbIngredient(SourcedMixin, Base):
    __tablename__ = "kb_ingredient"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # for example "ING-0001"
    canonical_name: Mapped[str] = mapped_column(String(200), index=True)
    synonyms: Mapped[list] = mapped_column(JSON, default=list)
    classes: Mapped[list] = mapped_column(JSON, default=list)
    narrow_window: Mapped[bool] = mapped_column(Boolean, default=False)


class KbMedicine(SourcedMixin, Base):
    __tablename__ = "kb_medicine"

    id: Mapped[int] = mapped_column(primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(200), index=True)
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    generic_name: Mapped[str | None] = mapped_column(String(200))
    dosage_form: Mapped[str | None] = mapped_column(String(100))
    therapeutic_class: Mapped[str | None] = mapped_column(String(200))
    indication_text: Mapped[str | None] = mapped_column(Text)
    indication_source: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list] = mapped_column(JSON, default=list)

    # A combination medicine is one row with several ingredient links (requirement 6.2).
    ingredients: Mapped[list["KbMedicineIngredient"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class KbMedicineIngredient(Base):
    __tablename__ = "kb_medicine_ingredient"
    __table_args__ = (
        CheckConstraint(
            "strength_basis IS NULL OR strength_basis IN ('per_unit', 'per_ml')",
            name="ck_kb_medicine_ingredient_basis",
        ),
    )

    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("kb_medicine.id", ondelete="CASCADE"), primary_key=True
    )
    ingredient_id: Mapped[str] = mapped_column(
        ForeignKey("kb_ingredient.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    strength_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    strength_unit: Mapped[str | None] = mapped_column(String(20))  # mcg | mg | g | IU | other
    strength_basis: Mapped[str | None] = mapped_column(String(20))  # per_unit | per_ml


class KbInteractionRule(SourcedMixin, Base):
    __tablename__ = "kb_interaction_rule"
    __table_args__ = (
        CheckConstraint("a_kind IN ('ingredient', 'class')", name="ck_kb_interaction_a_kind"),
        CheckConstraint("b_kind IN ('ingredient', 'class')", name="ck_kb_interaction_b_kind"),
        CheckConstraint(
            "severity IN ('information', 'caution', 'high')", name="ck_kb_interaction_severity"
        ),
    )

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # for example "rule-int-001"
    a_kind: Mapped[str] = mapped_column(String(20))  # ingredient | class
    a_ref: Mapped[str] = mapped_column(String(200), index=True)
    b_kind: Mapped[str] = mapped_column(String(20))
    b_ref: Mapped[str] = mapped_column(String(200), index=True)
    severity: Mapped[str] = mapped_column(String(20))  # information | caution | high
    source_severity_label: Mapped[str | None] = mapped_column(String(200))
    explanation_en: Mapped[str] = mapped_column(Text)
    explanation_hi: Mapped[str | None] = mapped_column(Text)


class KbDoseLimitRule(SourcedMixin, Base):
    __tablename__ = "kb_dose_limit_rule"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    ingredient_id: Mapped[str] = mapped_column(
        ForeignKey("kb_ingredient.id", ondelete="CASCADE"), index=True
    )
    # Age band in whole years, bounds inclusive. None means open ended (requirement 6.4).
    age_min: Mapped[int | None] = mapped_column(Integer)
    age_max: Mapped[int | None] = mapped_column(Integer)
    max_daily_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)


class KbMonitoringRule(SourcedMixin, Base):
    __tablename__ = "kb_monitoring_rule"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    ingredient_id: Mapped[str] = mapped_column(
        ForeignKey("kb_ingredient.id", ondelete="CASCADE"), index=True
    )
    guidance_en: Mapped[str] = mapped_column(Text)
    guidance_hi: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON, default=list)


class KbConditionRule(SourcedMixin, Base):
    __tablename__ = "kb_condition_rule"
    __table_args__ = (
        CheckConstraint("a_kind IN ('ingredient', 'class')", name="ck_kb_condition_a_kind"),
        CheckConstraint(
            "severity IN ('information', 'caution', 'high')", name="ck_kb_condition_severity"
        ),
    )

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    a_kind: Mapped[str] = mapped_column(String(20))  # ingredient | class
    a_ref: Mapped[str] = mapped_column(String(200), index=True)
    condition_terms: Mapped[list] = mapped_column(JSON, default=list)
    severity: Mapped[str] = mapped_column(String(20))
    explanation_en: Mapped[str] = mapped_column(Text)
    explanation_hi: Mapped[str | None] = mapped_column(Text)


class KbSeparationRule(SourcedMixin, Base):
    __tablename__ = "kb_separation_rule"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    a_ref: Mapped[str] = mapped_column(String(50), index=True)  # ingredient id
    b_ref: Mapped[str] = mapped_column(String(50), index=True)  # ingredient id
    min_gap_minutes: Mapped[int] = mapped_column(Integer)
    explanation_en: Mapped[str] = mapped_column(Text)
