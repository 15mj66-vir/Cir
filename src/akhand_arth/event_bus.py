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

    Each event snapshots its subscriber set on first publish. Later subscriptions
    do not retroactively become required recipients of retained historical events.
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
        self._delivered: dict[str, set[str]] = {}
        self._required: dict[str, set[str]] = {}
        self._inflight: dict[str, set[str]] = {}
        self._order: deque[str] = deque()

    def subscribe(self, event_type: str, subscriber_id: str, callback: Subscriber) -> None:
        if not event_type or not subscriber_id or not callable(callback):
            raise ValueError("event type, subscriber ID and callable callback are required")
        with self._lock:
            entries = self._subscribers[event_type]
            if any(name == subscriber_id for name, _ in entries):
                raise ValueError(f"duplicate subscriber: {subscriber_id}")
            entries.append((subscriber_id, callback))

    def _make_room_for_event(self) -> None:
        """Evict the oldest completed event, never an active delivery."""
        while len(self._order) >= self._max_events:
            evictable = None
            for event_id in self._order:
                if self._inflight.get(event_id):
                    continue
                if self._required[event_id].issubset(self._delivered[event_id]):
                    evictable = event_id
                    break
            if evictable is None:
                raise RuntimeError("event retention capacity exhausted by unfinished deliveries")
            self._order.remove(evictable)
            self._seen.pop(evictable, None)
            self._delivered.pop(evictable, None)
            self._required.pop(evictable, None)
            self._inflight.pop(evictable, None)

    def publish(self, event: EventEnvelope) -> DispatchResult:
        now = self._clock()
        if event.expires_at <= now:
            raise ValueError("expired event rejected")
        with self._lock:
            previous = self._seen.get(event.event_id)
            duplicate = previous is not None
            if duplicate and previous != event.fingerprint:
                raise ValueError("event ID reused with different content")
            if not duplicate:
                targets = tuple(self._subscribers.get(event.event_type, ()))
                self._make_room_for_event()
                self._seen[event.event_id] = event.fingerprint
                self._delivered[event.event_id] = set()
                self._required[event.event_id] = {subscriber_id for subscriber_id, _ in targets}
                self._inflight[event.event_id] = set()
                self._order.append(event.event_id)
            else:
                completed = self._delivered[event.event_id]
                in_flight = self._inflight[event.event_id]
                callbacks = dict(self._subscribers.get(event.event_type, ()))
                targets = tuple(
                    (subscriber_id, callbacks[subscriber_id])
                    for subscriber_id in self._required[event.event_id]
                    if subscriber_id in callbacks
                    and subscriber_id not in completed
                    and subscriber_id not in in_flight
                )

            completed = self._delivered[event.event_id]
            in_flight = self._inflight[event.event_id]
            in_flight.update(subscriber_id for subscriber_id, _ in targets)

        delivered: list[str] = []
        failures: list[DeliveryFailure] = []
        for subscriber_id, callback in targets:
            succeeded = False
            try:
                callback(event)
                succeeded = True
                delivered.append(subscriber_id)
            except Exception as exc:
                failures.append(
                    DeliveryFailure(subscriber_id, f"{type(exc).__name__}: {exc}")
                )
            finally:
                with self._lock:
                    in_flight = self._inflight.get(event.event_id)
                    completed = self._delivered.get(event.event_id)
                    if in_flight is not None:
                        in_flight.discard(subscriber_id)
                    if succeeded and completed is not None:
                        completed.add(subscriber_id)
        return DispatchResult(
            event.event_id, tuple(delivered), tuple(failures), duplicate=duplicate
        )

    def retained_event_ids(self) -> tuple[str, ...]:
        """Return the bounded idempotency window, oldest first."""
        with self._lock:
            return tuple(self._order)
