"""Helpers shared by the ORM models.

Time conventions (SQLite does not store time zones):
- Instants such as ``created_at`` and ``acted_at`` are stored as naive UTC (see ``utcnow``).
- Wall-clock values that belong to the patient's day (profile routine times, ``clock_time``,
  ``local_date``, ``scheduled_time``) are stored as naive local time in ``APP_TIMEZONE``.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Current UTC time as a naive datetime, used as the default for instant columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
