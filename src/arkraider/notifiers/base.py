"""The notifier interface and how a notifier is attached to the event bus (REQ-079).

A notifier only sends. Errors are raised, so the `EventBus` reports them through
`on_error` while storage and monitoring carry on. After a successful alert an
`AlertDelivered` message goes back onto the bus; the history store records it.
"""

from __future__ import annotations

from typing import Protocol

from arkraider.adapters.health import HealthChange
from arkraider.domain.clock import Clock
from arkraider.monitor.bus import EventBus
from arkraider.monitor.messages import Alert, AlertDelivered


class Notifier(Protocol):
    @property
    def channel(self) -> str:
        """Stored with each delivered alert, e.g. 'telegram'."""
        ...

    async def notify_alert(self, alert: Alert) -> None:
        """Send an alert; raise if it could not be delivered."""
        ...

    async def notify_ops(self, change: HealthChange) -> None:
        """Send a system message (adapter paused, failing, recovered)."""
        ...


def subscribe_notifier(bus: EventBus, notifier: Notifier, clock: Clock) -> None:
    """Subscribe after the history store, so an alert is stored before it is sent."""

    async def on_alert(alert: Alert) -> None:
        await notifier.notify_alert(alert)
        await bus.publish(
            AlertDelivered(event=alert.event, channel=notifier.channel, delivered_at=clock.now())
        )

    bus.subscribe(Alert, on_alert)
    bus.subscribe(HealthChange, notifier.notify_ops)
