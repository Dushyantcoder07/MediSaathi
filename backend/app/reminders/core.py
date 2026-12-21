"""Pure dose-status rules (Requirements 22.4 to 22.6, 22.9, 22.10).

State machine:
    Pending -> Taken | Skipped           (User)
    Pending -> Missed                    (sync only, after the Grace_Window)
    Missed  -> Taken | Skipped           (User correction)
    Taken  <-> Skipped                   (User correction)
    Taken | Skipped -> Pending           (undo, only while the Grace_Window has not passed)

Times are local wall-clock naive datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

PENDING, TAKEN, SKIPPED, MISSED = "pending", "taken", "skipped", "missed"
USER_STATUSES = {PENDING, TAKEN, SKIPPED}
MISSED_GUIDANCE_KEY = "dose.missed_guidance"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str | None = None  # error code when not allowed


def grace_end(scheduled: datetime, grace_minutes: int) -> datetime:
    return scheduled + timedelta(minutes=grace_minutes)


def is_missed(status: str, scheduled: datetime, now: datetime, grace_minutes: int) -> bool:
    """A Pending event becomes Missed once its Grace_Window has passed."""
    return status == PENDING and grace_end(scheduled, grace_minutes) < now


def is_due(status: str, scheduled: datetime, now: datetime, grace_minutes: int) -> bool:
    """Pending, time reached, and still inside the Grace_Window."""
    return status == PENDING and scheduled <= now <= grace_end(scheduled, grace_minutes)


def can_set(
    old: str, new: str, scheduled: datetime, now: datetime, grace_minutes: int
) -> Decision:
    """Whether the User may change ``old`` to ``new`` at ``now``."""
    if new not in USER_STATUSES:
        return Decision(False, "status_not_allowed")  # Missed is set only by sync
    if old == new:
        return Decision(True)
    if new == PENDING:
        if old == MISSED:
            return Decision(False, "undo_not_allowed")
        if now > grace_end(scheduled, grace_minutes):
            return Decision(False, "undo_window_passed")
        return Decision(True)
    # Taken or Skipped. A dose may be recorded from one Grace_Window before its time, so a
    # dose taken a little early can be marked, but tomorrow's doses cannot.
    if now < scheduled - timedelta(minutes=grace_minutes):
        return Decision(False, "too_early")
    return Decision(True)
