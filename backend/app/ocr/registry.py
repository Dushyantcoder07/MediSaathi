"""Registry of OCR engines. ``OCR_ENGINE`` selects the one to use."""

from collections.abc import Callable

from app.config import Settings
from app.ocr.base import OcrEngine
from app.ocr.types import OcrUnavailable

EngineFactory = Callable[[Settings], OcrEngine]

_FACTORIES: dict[str, EngineFactory] = {}


class UnknownOcrEngine(OcrUnavailable):
    """``OCR_ENGINE`` names an engine that is not registered.

    It is an ``OcrUnavailable``, so a configuration mistake leads to manual entry and does not
    stop the application.
    """


def register(name: str, factory: EngineFactory) -> None:
    _FACTORIES[name.strip().lower()] = factory


def registered_names() -> list[str]:
    return sorted(_FACTORIES)


def create(name: str, settings: Settings) -> OcrEngine:
    factory = _FACTORIES.get(name.strip().lower())
    if factory is None:
        raise UnknownOcrEngine(
            f"OCR engine '{name}' is not registered. Registered engines: "
            f"{', '.join(registered_names()) or 'none'}."
        )
    return factory(settings)
