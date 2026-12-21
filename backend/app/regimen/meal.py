"""Parse the meal relation of a dose: ``before food``, ``AC``, ``खाने के बाद``, ``HS``."""

from __future__ import annotations

from ._text import alternation, compile_ascii, hindi, normalize_text
from .types import MealRelation

_MEAL_WORD = r"(?:food|meals?|eating|breakfast|lunch|dinner)"


def _hi(*phrases: str) -> str:
    return alternation(hindi(*phrases))


# Each relation maps to one regex. A text that matches exactly one relation gets
# it; a text that matches several (other than empty stomach plus before food)
# is conflicting and stays Unspecified rather than guessing.
_PATTERNS = (
    (
        MealRelation.NO_FOOD_RESTRICTION,
        compile_ascii(
            r"with or without (?:food|meals?)"
            r"|(?:irrespective|regardless|independent) of (?:food|meals?)"
            r"|no (?:food )?restriction"
            r"|not related to (?:food|meals?)"
            r"|(?:food|meals?) (?:does not|doesn't|do not) matter"
        ),
    ),
    (
        MealRelation.EMPTY_STOMACH,
        compile_ascii(
            r"empty stomach|(?<![a-z])fasting(?![a-z])|khali pet|" + _hi("खाली पेट")
        ),
    ),
    (
        MealRelation.AT_BEDTIME,
        compile_ascii(
            r"bed ?time|(?<![a-z])hs(?![a-z])|before (?:going to )?(?:bed|sleep(?:ing)?)|"
            + _hi("सोने से पहले", "सोते समय", "सोने के समय")
        ),
    ),
    (
        MealRelation.BEFORE_FOOD,
        compile_ascii(
            rf"before (?:\w+ )?{_MEAL_WORD}|(?<![a-z])ac(?![a-z])|pre-? ?meals?|"
            + _hi("खाने से पहले", "भोजन से पहले", "नाश्ते से पहले")
        ),
    ),
    (
        MealRelation.AFTER_FOOD,
        compile_ascii(
            rf"after (?:\w+ )?{_MEAL_WORD}|(?<![a-z])pc(?![a-z])|post-? ?meals?|"
            + _hi("खाने के बाद", "भोजन के बाद", "नाश्ते के बाद")
        ),
    ),
    (
        MealRelation.WITH_FOOD,
        compile_ascii(
            rf"with (?:\w+ )?{_MEAL_WORD}|during (?:\w+ )?{_MEAL_WORD}|"
            + _hi("खाने के साथ", "भोजन के साथ", "नाश्ते के साथ")
        ),
    ),
)

_BEFORE_AND_AFTER = compile_ascii(
    r"(?<![a-z])before(?![a-z]).*(?<![a-z])after(?![a-z])"
    r"|(?<![a-z])after(?![a-z]).*(?<![a-z])before(?![a-z])"
    r"|" + _hi("से पहले") + r".*" + _hi("के बाद")
    + r"|" + _hi("के बाद") + r".*" + _hi("से पहले")
)


def parse_meal_relation(text: str | None) -> MealRelation:
    """Parse a meal relation; unrecognised or conflicting text gives ``UNSPECIFIED``."""
    s = normalize_text(text)
    if not s or _BEFORE_AND_AFTER.search(s):
        return MealRelation.UNSPECIFIED
    matched = {relation for relation, rx in _PATTERNS if rx.search(s)}
    if len(matched) == 1:
        return next(iter(matched))
    if matched == {MealRelation.EMPTY_STOMACH, MealRelation.BEFORE_FOOD}:
        return MealRelation.EMPTY_STOMACH
    return MealRelation.UNSPECIFIED
