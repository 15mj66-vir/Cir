"""Latched market-data circuit breaker with optional durable SQLite state."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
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
                state TEXT NOT NULL, reason TEXT NOT NULL, changed_at TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 0
            )""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(breaker_state)")}
            if "version" not in columns:
                db.execute(
                    "ALTER TABLE breaker_state "
                    "ADD COLUMN version INTEGER NOT NULL DEFAULT 0"
                )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database_path, timeout=15)
        try:
            db.execute("PRAGMA synchronous=FULL")
            with db:  # commit on success, roll back on error
                yield db
        finally:
            db.close()

    def load(self) -> BreakerSnapshot | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT state,reason,changed_at FROM breaker_state WHERE singleton_id=1"
            ).fetchone()
        if row is None:
            return None
        return BreakerSnapshot(BreakerState(row[0]), row[1], datetime.fromisoformat(row[2]))

    def load_versioned(self) -> tuple[BreakerSnapshot | None, int]:
        with self._connect() as db:
            row = db.execute(
                "SELECT state,reason,changed_at,version FROM breaker_state WHERE singleton_id=1"
            ).fetchone()
        if row is None:
            return None, 0
        return BreakerSnapshot(BreakerState(row[0]), row[1], datetime.fromisoformat(row[2])), row[3]

    def save(self, snapshot: BreakerSnapshot) -> int:
        if not isinstance(snapshot.state, BreakerState):
            raise CircuitBreakerError("invalid circuit-breaker state")
        if not snapshot.reason.strip():
            raise CircuitBreakerError("circuit-breaker reason is required")
        if snapshot.changed_at.tzinfo is None or snapshot.changed_at.utcoffset() is None:
            raise CircuitBreakerError("circuit-breaker timestamp must be timezone-aware")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT version FROM breaker_state WHERE singleton_id=1").fetchone()
            version = (row[0] if row else 0) + 1
            db.execute("""INSERT INTO breaker_state(singleton_id,state,reason,changed_at,version)
                VALUES(1,?,?,?,?) ON CONFLICT(singleton_id) DO UPDATE SET
                state=excluded.state,reason=excluded.reason,changed_at=excluded.changed_at,
                version=excluded.version""",
                (snapshot.state.value, snapshot.reason, snapshot.changed_at.isoformat(), version))
        return version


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
            if health.checked_at <= self._snapshot.changed_at:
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
