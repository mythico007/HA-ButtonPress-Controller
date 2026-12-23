"""Independent, asynchronous state machines for button events."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from .const import EVENT_MAP, TRIGGER_EVENTS

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """Repeat settings for one button."""

    mode: str = "fixed"
    interval: float = 0.5
    max_repeats: int = 20
    timeout: float = 60


class Button:
    """Process a single event entity without depending on Home Assistant."""

    def __init__(
        self,
        entity_id: str,
        settings: Settings,
        emit: Callable[[str, str, int], None],
        changed: Callable[[], None] | None = None,
        pending: Callable[[str], Iterable[asyncio.Future]] | None = None,
    ) -> None:
        self.entity_id = entity_id
        self.settings = settings
        self.emit = emit
        self.changed = changed or (lambda: None)
        self.pending = pending or (lambda _entity_id: ())
        self.state = "IDLE"
        self.last_event = None
        self.last_event_time = None
        self.last_timestamp: datetime | None = None
        self.repeat_count = 0
        self.last_abort_reason = None
        self.ignored_events = 0
        self.available = False
        self._task: asyncio.Task | None = None

    @staticmethod
    def timestamp(value: str | None) -> datetime | None:
        """Parse event entity state as an absolute timestamp."""
        if not value or value in ("unknown", "unavailable"):
            return None
        try:
            result = datetime.fromisoformat(value)
            if result.tzinfo is None:
                return None
            return result.astimezone(UTC)
        except ValueError:
            return None

    def baseline(self, value: str | None) -> None:
        """Remember restored state without generating an event."""
        stamp = self.timestamp(value)
        self.available = value not in (None, "unknown", "unavailable")
        if stamp is not None and (
            self.last_timestamp is None or stamp > self.last_timestamp
        ):
            self.last_timestamp = stamp

    def disconnect(self, reason: str = "connection_lost") -> None:
        """Stop an active hold when the device is unavailable."""
        self.available = False
        self.stop(reason)

    def process(
        self,
        old: str | None,
        new: str | None,
        event_type: str | None,
        press_count: int | None = None,
    ) -> None:
        """Accept only a newer event timestamp, never a restored snapshot."""
        try:
            self._process(old, new, event_type, press_count)
        finally:
            self.changed()

    def _process(
        self,
        old: str | None,
        new: str | None,
        event_type: str | None,
        press_count: int | None,
    ) -> None:
        if new in (None, "unknown", "unavailable"):
            self.ignored_events += 1
            self.disconnect()
            return
        if old in (None, "unknown", "unavailable") or not self.available:
            self.ignored_events += 1
            self.baseline(new)
            return
        stamp = self.timestamp(new)
        if (
            stamp is None
            or new == old
            or (self.last_timestamp is not None and stamp <= self.last_timestamp)
        ):
            self.ignored_events += 1
            return
        self.last_timestamp = stamp
        if event_type == "multi_press":
            normalized = (
                {2: "double_press", 3: "triple_press"}.get(press_count)
                if isinstance(press_count, int)
                else None
            )
        else:
            normalized = EVENT_MAP.get(event_type)
        if normalized is None:
            self.ignored_events += 1
            _LOGGER.warning(
                "Ignoring unsupported event type %r on %s", event_type, self.entity_id
            )
            return
        self._handle_event(normalized, stamp)

    def process_trigger(self, normalized: str) -> None:
        """Process a user-selected HA trigger without inventing timestamps."""
        try:
            if normalized not in TRIGGER_EVENTS:
                raise ValueError(f"Unsupported trigger event: {normalized}")
            self._handle_event(normalized, datetime.now(UTC))
        finally:
            self.changed()

    def _handle_event(self, normalized: str, stamp: datetime) -> None:
        self.last_event = normalized
        self.last_event_time = stamp.isoformat()
        if normalized == "long_press_start":
            self.stop("new_press")
            self.repeat_count = 0
            self.last_abort_reason = None
            self.state = "HOLDING"
            self.emit(self.entity_id, normalized, 0)
            self._task = asyncio.create_task(self._repeat())
        elif normalized == "long_press_end":
            if self.state != "HOLDING":
                self.ignored_events += 1
                return
            count = self.repeat_count
            self.state = "RELEASING"
            self.stop("release")
            self.emit(self.entity_id, normalized, count)
        else:
            self.stop("new_press")
            self.repeat_count = 0
            self.state = "PRESSED"
            self.emit(self.entity_id, normalized, 0)
            self.state = "IDLE"

    async def _repeat(self) -> None:
        """Repeat at the configured interval, bounded by the safety timeout."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.settings.timeout
        try:
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    self.last_abort_reason = "timeout"
                    self.state = "IDLE"
                    return
                limited = self.settings.mode in ("fixed", "until_release_limited")
                if limited and self.repeat_count >= self.settings.max_repeats:
                    self.last_abort_reason = "max_repeats"
                    self.changed()
                    await asyncio.sleep(remaining)
                    self.state = "IDLE"
                    return
                await asyncio.sleep(min(self.settings.interval, remaining))
                if loop.time() >= deadline:
                    self.last_abort_reason = "timeout"
                    self.state = "IDLE"
                    return
                self.repeat_count += 1
                self.emit(self.entity_id, "long_press_repeat", self.repeat_count)
                self.changed()
                # The interval is measured from completion of the previous action.
                running = [
                    task for task in self.pending(self.entity_id) if not task.done()
                ]
                if running:
                    await asyncio.wait(running, timeout=max(deadline - loop.time(), 0))
        except asyncio.CancelledError:
            raise
        except Exception:
            self.state = "ERROR"
            self.last_abort_reason = "error"
            _LOGGER.exception("Repeat processing failed for %s", self.entity_id)
        finally:
            if self._task is asyncio.current_task():
                self._task = None
            self.changed()

    def stop(self, reason: str) -> asyncio.Task | None:
        """Cancel the hold task and reset transient state."""
        task = self._task
        if task is not None:
            task.cancel()
            self._task = None
        if self.state in ("HOLDING", "RELEASING", "ERROR"):
            self.last_abort_reason = reason
        self.state = "IDLE"
        return task

    def diagnostics(self) -> dict:
        return {
            "state": self.state,
            "last_event": self.last_event,
            "last_event_time": self.last_event_time,
            "last_timestamp": self.last_timestamp.isoformat()
            if self.last_timestamp
            else None,
            "repeat_count": self.repeat_count,
            "repeat_mode": self.settings.mode,
            "last_abort_reason": self.last_abort_reason,
            "ignored_events": self.ignored_events,
            "available": self.available,
        }
