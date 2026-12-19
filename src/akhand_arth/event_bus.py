"""Thread-safe in-process event bus foundation for department integration.

This is deliberately an in-process prototype, not a durable distributed broker.
Persisted delivery, cross-process ordering and replay require an external queue.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, Field, model_validator

from .contracts import Contract, utc_now


class EventEnvelope(Contract):
    """Versioned, traceable department-to-department event."""

    event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=1, max_length=128)
    schema_version: int = Field(ge=1)
    correlation_id: str = Field(min_length=1, max_length=128)
    source_department: str = Field(min_length=1, max_length=128)
    created_at: AwareDatetime = Field(default_factory=utc_now)
    expires_at: AwareDatetime
    payload: dict[str, Any]

    @model_validator(mode="after")
    def expiry_after_creation(self) -> EventEnvelope:
        if self.expires_at <= self.created_at:
            raise ValueError("event expiry must be later than creation")
        return self

    @property
    def fingerprint(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


@dataclass(frozen=True)
class DeliveryFailure:
    subscriber: str
    error: str


@dataclass(frozen=True)
class DispatchResult:
    event_id: str
    delivered_to: tuple[str, ...]
    failures: tuple[DeliveryFailure, ...]
    duplicate: bool = False


Subscriber = Callable[[EventEnvelope], None]


class InMemoryEventBus:
    """Bounded, thread-safe dispatcher with idempotent event IDs.

    Callbacks run outside the bus lock. A subscriber exception is isolated and
    reported; it never makes the event look successfully delivered to that
    subscriber. This bus is not durable and must not be used as a production
    cross-process queue.
    """

    def __init__(self, *, max_events: int = 10_000, clock: Callable[[], datetime] = utc_now):
        if max_events < 1:
            raise ValueError("max_events must be positive")
        self._max_events = max_events
        self._clock = clock
        self._lock = threading.RLock()
        self._subscribers: dict[str, list[tuple[str, Subscriber]]] = defaultdict(list)
        self._seen: dict[str, str] = {}
        self._order: deque[str] = deque()

    def subscribe(self, event_type: str, subscriber_id: str, callback: Subscriber) -> None:
        if not event_type or not subscriber_id or not callable(callback):
            raise ValueError("event type, subscriber ID and callable callback are required")
        with self._lock:
            entries = self._subscribers[event_type]
            if any(name == subscriber_id for name, _ in entries):
                raise ValueError(f"duplicate subscriber: {subscriber_id}")
            entries.append((subscriber_id, callback))

    def publish(self, event: EventEnvelope) -> DispatchResult:
        now = self._clock()
        if event.expires_at <= now:
            raise ValueError("expired event rejected")
        with self._lock:
            previous = self._seen.get(event.event_id)
            if previous is not None:
                if previous != event.fingerprint:
                    raise ValueError("event ID reused with different content")
                return DispatchResult(event.event_id, (), (), duplicate=True)
            targets = tuple(self._subscribers.get(event.event_type, ()))
            self._seen[event.event_id] = event.fingerprint
            self._order.append(event.event_id)
            while len(self._order) > self._max_events:
                expired_id = self._order.popleft()
                self._seen.pop(expired_id, None)

        delivered: list[str] = []
        failures: list[DeliveryFailure] = []
        for subscriber_id, callback in targets:
            try:
                callback(event)
                delivered.append(subscriber_id)
            except Exception as exc:
                failures.append(
                    DeliveryFailure(subscriber_id, f"{type(exc).__name__}: {exc}")
                )
        return DispatchResult(event.event_id, tuple(delivered), tuple(failures))

    def retained_event_ids(self) -> tuple[str, ...]:
        """Return the bounded idempotency window, oldest first."""
        with self._lock:
            return tuple(self._order)
