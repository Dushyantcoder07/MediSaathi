"""Instruction card and phrase schemas (Requirements 17, 18)."""

from pydantic import BaseModel, Field


class TextWithNotice(BaseModel):
    text: str
    language: str = "en"
    notice: str | None = None  # rendered notice text, for example "available only in English"


class TranslatedInstruction(BaseModel):
    text: str
    original: str
    machine_translated: bool = False
    notice: str | None = None


class InstructionCard(BaseModel):
    """What to know about one active medicine, in the instruction language.

    Dose, strength, and times are copied exactly as stored (Requirement 17.4).
    """

    medicine_id: int
    medicine_name: str
    strength: str | None = None
    dose: str | None = None
    when: list[str] = Field(default_factory=list)
    food: str
    purpose: TextWithNotice
    warnings: list[TextWithNotice] = Field(default_factory=list)
    special_instructions: TranslatedInstruction | None = None
    if_unclear: str
    verification_notice: str
    labels: dict[str, str] = Field(default_factory=dict)
    marwari_fallback_notice: str | None = None


class InstructionsResponse(BaseModel):
    language: str
    dataset_label: str | None = None
    disclaimer: str
    cards: list[InstructionCard] = Field(default_factory=list)


class PhraseEntry(BaseModel):
    text: str
    language_used: str
    fallback_used: bool = False
    reviewed: bool = True


class PhrasesResponse(BaseModel):
    language: str
    phrases: dict[str, PhraseEntry] = Field(default_factory=dict)
