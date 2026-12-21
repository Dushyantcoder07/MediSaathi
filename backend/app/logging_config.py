"""Logging setup with a filter that removes sensitive values from log records.

Services call `register_sensitive(...)` with patient names, OCR text, and file names
when they handle them. API keys are registered at startup.
"""

import logging
import re
from collections.abc import Iterable

REDACTED = "[redacted]"


class RedactingFilter(logging.Filter):
    """Replaces every registered sensitive value (case-insensitive) in a log record."""

    def __init__(self, values: Iterable[str] = ()):
        super().__init__()
        self._values: set[str] = set()
        self._pattern: re.Pattern | None = None
        self.add(*values)

    def add(self, *values: str) -> None:
        self._values |= {v.strip() for v in values if v and v.strip()}
        # Longest first, so a value that contains another one is replaced as a whole.
        ordered = sorted(self._values, key=len, reverse=True)
        self._pattern = (
            re.compile("|".join(re.escape(v) for v in ordered), re.IGNORECASE) if ordered else None
        )

    def filter(self, record: logging.LogRecord) -> bool:
        pattern = self._pattern
        if pattern is None:
            return True
        record.msg = pattern.sub(REDACTED, record.getMessage())
        record.args = None
        # Format the traceback now so that exception messages are redacted too.
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = pattern.sub(REDACTED, record.exc_text)
        return True


redactor = RedactingFilter()


def register_sensitive(*values: str) -> None:
    """Make sure these values never appear in log output."""
    redactor.add(*values)


def setup_logging(secrets: Iterable[str] = ()) -> None:
    """Configure basic logging and attach the redacting filter to every handler."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            handler.addFilter(redactor)  # adding the same filter twice has no effect
    redactor.add(*secrets)
