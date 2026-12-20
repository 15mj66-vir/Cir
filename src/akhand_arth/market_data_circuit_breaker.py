"""Latched market-data circuit breaker with optional durable SQLite state."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from akhand_arth.feed_health import FeedHealth, FeedStatus


class CircuitBreakerError(ValueError):
    """Raised when an unsafe circuit-breaker transition is requested."""


class BreakerState(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"


@dataclass(frozen=True)
class BreakerSnapshot:
    state: BreakerState
    reason: str
    changed_at: datetime


class SQLiteCircuitBreakerStore:
    """Single-node durable breaker snapshot; manual reset remains an explicit action."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise CircuitBreakerError("file-backed breaker database required")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS breaker_state (
                singleton_id INTEGER PRIMARY KEY CHECK(singleton_id=1),
                state TEXT NOT NULL, reason TEXT NOT NULL, changed_at TEXT NOT NULL
            )""")

    def _connect(self):
        return sqlite3.connect(self.database_path, timeout=15)

    def load(self) -> BreakerSnapshot | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT state,reason,changed_at FROM breaker_state WHERE singleton_id=1"
            ).fetchone()
        if row is None:
            return None
        return BreakerSnapshot(BreakerState(row[0]), row[1], datetime.fromisoformat(row[2]))

    def save(self, snapshot: BreakerSnapshot) -> None:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO breaker_state(singleton_id,state,reason,changed_at)
                VALUES(1,?,?,?) ON CONFLICT(singleton_id) DO UPDATE SET
                state=excluded.state,reason=excluded.reason,changed_at=excluded.changed_at""",
                (snapshot.state.value, snapshot.reason, snapshot.changed_at.isoformat()))


class MarketDataCircuitBreaker:
    """Once opened, remains open until a deliberate reset with healthy feed evidence."""

    def __init__(self, *, started_at: datetime,
                 store: SQLiteCircuitBreakerStore | None = None):
        if started_at.tzinfo is None or started_at.utcoffset() is None:
            raise CircuitBreakerError("started_at must be timezone-aware")
        self._store = store
        self._snapshot = (
            store.load() if store is not None else None
        ) or BreakerSnapshot(BreakerState.CLOSED, "initialized", started_at)
        if store is not None and store.load() is None:
            store.save(self._snapshot)

    @property
    def snapshot(self) -> BreakerSnapshot:
        return self._snapshot

    def _set(self, snapshot: BreakerSnapshot) -> BreakerSnapshot:
        if self._store is not None:
            self._store.save(snapshot)
        self._snapshot = snapshot
        return snapshot

    def observe(self, health: FeedHealth) -> BreakerSnapshot:
        if health.checked_at.tzinfo is None or health.checked_at.utcoffset() is None:
            raise CircuitBreakerError("feed health checked_at must be timezone-aware")
        if health.status is not FeedStatus.HEALTHY:
            return self._set(BreakerSnapshot(
                BreakerState.OPEN, health.reason, health.checked_at,
            ))
        return self._snapshot

    def manual_reset(self, *, health: FeedHealth, operator: str) -> BreakerSnapshot:
        if not operator.strip():
            raise CircuitBreakerError("operator identity is required for reset")
        if health.status is not FeedStatus.HEALTHY:
            raise CircuitBreakerError("cannot reset while feed is not HEALTHY")
        if self._snapshot.state is BreakerState.OPEN:
            if health.checked_at < self._snapshot.changed_at:
                raise CircuitBreakerError("reset evidence predates breaker trip")
            return self._set(BreakerSnapshot(
                BreakerState.CLOSED, f"manual reset by {operator.strip()}",
                health.checked_at,
            ))
        return self._snapshot

    def allows_new_proposals(self, health: FeedHealth) -> bool:
        return (
            self._snapshot.state is BreakerState.CLOSED
            and health.status is FeedStatus.HEALTHY
        )
