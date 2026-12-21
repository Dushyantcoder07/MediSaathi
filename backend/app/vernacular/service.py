"""Vernacular Assistant service: localised safety and schedule text, instruction cards, and
the phrase list (Requirements 17, 18).

No medical text is generated here. Everything shown comes from prescription data, the
Medicine Knowledge Base, or curated phrases (Requirement 17.13); only free-text special
instructions go to the LLM, and they are labelled machine-translated.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError, ErrorCode
from app.knowledge import service as knowledge_service
from app.llm_gateway import get_gateway
from app.models import ConfirmedMedicine, KbMedicine, PatientProfile
from app.regimen import format_frequency
from app.regimen.types import FrequencyKind
from app.scheduling import service as schedule_service
from app.scheduling.timemodel import format_clock
from app.schemas.instructions import (
    InstructionCard,
    InstructionsResponse,
    PhraseEntry,
    PhrasesResponse,
    TextWithNotice,
    TranslatedInstruction,
)
from app.schemas.safety import SafetyAnalysisResponse
from app.schemas.schedule import ScheduleRead
from app.vernacular.core import LANGUAGES, load_phrases, render_phrase
from app.vernacular.translate import translate_instruction

_CARD_LABELS = ("when", "dose", "food", "purpose", "warnings", "special_instructions", "if_unclear")


def t(key: str, lang: str, params: dict | None = None) -> str:
    return render_phrase(key, lang, params).text


def _marwari_notice(lang: str, keys: list[str]) -> str | None:
    if lang != "mwr":
        return None
    if any(render_phrase(k, lang).fallback_used for k in keys):
        return t("notice.marwari_fallback", lang)
    return None


# ---------------------------------------------------------------------------
# Safety and schedule responses
# ---------------------------------------------------------------------------


def localize_analysis(response: SafetyAnalysisResponse, lang: str) -> SafetyAnalysisResponse:
    """Curated titles and Verification_Notice; Hindi rule text only when curated, otherwise
    English with a notice (Requirement 17.12)."""
    for finding in response.findings:
        finding.title = t(finding.message_key, lang)
        label_key = finding.params.get("label_key") if finding.params else None
        finding.label = t(label_key, lang) if label_key else None
        if finding.severity.value in ("caution", "high") or finding.verification_required:
            finding.verification_notice = t("verification_notice", lang)
        explanation = finding.explanation
        if lang in ("hi", "mwr") and explanation.hi:
            finding.explanation_text = explanation.hi
            finding.explanation_notice = None
        else:
            finding.explanation_text = explanation.en or None
            finding.explanation_notice = (
                t("finding.explanation_english_only", lang)
                if lang != "en" and explanation.en else None
            )
    return response


def localize_schedule(schedule: ScheduleRead, lang: str) -> ScheduleRead:
    for entry in schedule.entries:
        entry.slot_label = t(f"slot.{entry.slot.value}", lang)
        entry.meal_relation_label = t(f"meal.{entry.meal_relation or 'Unspecified'}", lang)
    for conflict in schedule.conflicts:
        conflict.title = t(conflict.message_key, lang, conflict.params)
        conflict.verification_notice = t("verification_notice", lang)
    for item in schedule.unscheduled:
        item.reason_text = t(item.reason_key, lang, item.params)
    for assumption in schedule.assumptions:
        assumption.text = t(assumption.message_key, lang, assumption.params)
    schedule.banner = t("schedule.proposal_banner", lang) if schedule.status == "proposed" else None
    return schedule


# ---------------------------------------------------------------------------
# Instruction cards (Requirements 17.9 to 17.11)
# ---------------------------------------------------------------------------


def frequency_label(medicine: ConfirmedMedicine, lang: str) -> str:
    spec = schedule_service.frequency_spec(medicine)
    kind = spec.kind
    if kind is FrequencyKind.PATTERN:
        return t("frequency.pattern", lang, {"pattern": format_frequency(spec)})
    if kind is FrequencyKind.TIMES_PER_DAY:
        return t("frequency.times_per_day", lang, {"count": spec.doses_per_day})
    if kind is FrequencyKind.FIXED_TIMES:
        return t("frequency.fixed_times", lang, {"times": list(spec.fixed_times)})
    if kind is FrequencyKind.INTERVAL:
        return t("frequency.interval", lang, {"hours": spec.interval_hours})
    if kind is FrequencyKind.AS_NEEDED:
        return t("frequency.as_needed", lang)
    return t("frequency.unknown", lang)


def _schedule_times(session: Session, profile_id: int) -> dict[int, list[tuple[str, str]]]:
    """Medicine ID -> (clock, slot) of the schedule in effect, else the proposal."""
    schedule = schedule_service.in_effect_schedule(session, profile_id) or (
        schedule_service.current_schedule(session, profile_id)
    )
    times: dict[int, list[tuple[str, str]]] = {}
    for entry in sorted(schedule.entries if schedule else [], key=lambda e: e.clock_time):
        clock = format_clock(entry.clock_time.hour * 60 + entry.clock_time.minute)
        times.setdefault(entry.medicine_id, []).append((clock, entry.slot))
    return times


def _english_only(text: str, lang: str) -> TextWithNotice:
    return TextWithNotice(
        text=text, language="en",
        notice=t("notice.english_source", lang) if lang != "en" else None,
    )


def instruction_cards(
    session: Session, profile_id: int, lang: str, settings: Settings
) -> InstructionsResponse:
    profile = session.get(PatientProfile, profile_id)
    if profile is None:
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that profile.", 404)
    medicines = list(session.execute(
        select(ConfirmedMedicine)
        .where(ConfirmedMedicine.profile_id == profile_id, ConfirmedMedicine.active.is_(True))
        .order_by(ConfirmedMedicine.id)
    ).scalars())
    times = _schedule_times(session, profile_id)
    gateway = get_gateway(settings)
    cards: list[InstructionCard] = []
    for medicine in medicines:
        record = session.get(KbMedicine, medicine.kb_medicine_id) if medicine.kb_medicine_id else None
        relation = medicine.meal_relation or "Unspecified"
        when = [
            f"{clock} · {t(f'slot.{slot}', lang)}" for clock, slot in times.get(medicine.id, [])
        ] or [frequency_label(medicine, lang)]
        if record is not None and record.indication_text:
            purpose = _english_only(record.indication_text, lang)
        else:
            purpose = TextWithNotice(text=t("instruction.purpose_not_available", lang), language=lang)
        warnings = [_english_only(w, lang) for w in (record.warnings if record else []) if w]
        warnings.append(TextWithNotice(text=t("warning.general", lang), language=lang))
        special = None
        if medicine.special_instructions and medicine.special_instructions.strip():
            result = translate_instruction(
                session, medicine.special_instructions, lang, gateway,
                float(settings.llm_timeout_seconds),
            )
            special = TranslatedInstruction(
                text=result.text, original=result.original,
                machine_translated=result.machine_translated,
                notice=t(result.notice_key, lang) if result.notice_key else None,
            )
        keys = [f"meal.{relation}", "warning.general", "instruction.if_unclear",
                "verification_notice", *[f"card.{k}" for k in _CARD_LABELS]]
        cards.append(InstructionCard(
            medicine_id=medicine.id,
            medicine_name=medicine.display_name,
            strength=medicine.rx_strength_text,
            dose=medicine.dose_text,
            when=when,
            food=t(f"meal.{relation}", lang),
            purpose=purpose,
            warnings=warnings,
            special_instructions=special,
            if_unclear=t("instruction.if_unclear", lang),
            verification_notice=t("verification_notice", lang),
            labels={k: t(f"card.{k}", lang) for k in _CARD_LABELS},
            marwari_fallback_notice=_marwari_notice(lang, keys),
        ))
    return InstructionsResponse(
        language=lang,
        dataset_label=knowledge_service.get_dataset_label(session) or None,
        disclaimer=t("disclaimer", lang),
        cards=cards,
    )


def phrases(lang: str) -> PhrasesResponse:
    """Every English key rendered in ``lang`` with its fallback flags."""
    lang = lang if lang in LANGUAGES else "en"
    result = {}
    for key in sorted(load_phrases("en")):
        rendered = render_phrase(key, lang)
        result[key] = PhraseEntry(
            text=rendered.text, language_used=rendered.language_used,
            fallback_used=rendered.fallback_used, reviewed=rendered.reviewed,
        )
    return PhrasesResponse(language=lang, phrases=result)
