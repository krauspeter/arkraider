"""Messages on the event bus besides domain `Event`s and `HealthChange`s."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from arkraider.domain.events import Event
from arkraider.domain.models import WatchEntry


@dataclass(frozen=True, slots=True)
class Alert:
    """An event that passed alert selection and the cooldown - notify the owner."""

    entry: WatchEntry
    event: Event


@dataclass(frozen=True, slots=True)
class AlertDelivered:
    """A notifier delivered the alert for `event` - recorded in the alerts table."""

    event: Event
    channel: str
    delivered_at: datetime


@dataclass(frozen=True, slots=True)
class RoundCompleted:
    """One scheduler round is done - used for heartbeats and uptime pings (REQ-106, REQ-159)."""

    started_at: datetime
    finished_at: datetime
    polled: int
    skipped: int
    failed: int
