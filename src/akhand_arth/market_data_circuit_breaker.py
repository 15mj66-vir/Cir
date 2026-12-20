"""Latched market-data circuit breaker with explicit operator reset."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from akhand_arth.feed_health import FeedHealth, FeedStatus


class CircuitBreakerError(ValueError):
    "Raised when an unsafe circuit-breaker transition is requested."


class BreakerState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"


@dataclass(frozen=True)
class BreakerSnapshot:
    state: BreakerState
    reason: str
    changed_at: datetime


class MarketDataCircuitBreaker:
    """Once opened, remains open until a deliberate reset with healthy feed evidence."""

    def __init__(self, *, started_at: datetime):
        if started_at.tzinfo is None or started_at.utcoffset() is None:
            raise CircuitBreakerError("started_at must be timezone-aware")
        self._snapshot = BreakerSnapshot(BreakerState.CLOSED, "initialized", started_at)

    @property
    def snapshot(self) -> BreakerSnapshot:
        return self._snapshot

    def observe(self, health: FeedHealth) -> BreakerSnapshot:
        if health.checked_at.tzinfo is None or health.checked_at.utcoffset() is None:
            raise CircuitBreakerError("feed health checked_at must be timezone-aware")
        if health.status is not FeedStatus.HEALTHY:
            self._snapshot = BreakerSnapshot(
                BreakerState.OPEN, health.reason, health.checked_at,
            )
        return self._snapshot

    def manual_reset(self, *, health: FeedHealth, operator: str) -> BreakerSnapshot:
        if not operator.strip():
            raise CircuitBreakerError("operator identity is required for reset")
        if health.status is not FeedStatus.HEALTHY:
            raise CircuitBreakerError("cannot reset while feed is not HEALTHY")
        if self._snapshot.state is BreakerState.OPEN:
            if health.checked_at < self._snapshot.changed_at:
                raise CircuitBreakerError("reset evidence predates breaker trip")
            self._snapshot = BreakerSnapshot(
                BreakerState.CLOSED, f"manual reset by {operator.strip()}",
                health.checked_at,
            )
        return self._snapshot

    def allows_new_proposals(self, health: FeedHealth) -> bool:
        return (
            self._snapshot.state is BreakerState.CLOSED
            and health.status is FeedStatus.HEALTHY
        )
