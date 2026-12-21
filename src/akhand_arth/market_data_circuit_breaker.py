"""Durable, versioned market-data circuit-breaker state."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class BreakerState(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


@dataclass(frozen=True, slots=True)
class BreakerSnapshot:
    state: BreakerState
    reason: str
    changed_at: datetime


class SQLiteCircuitBreakerStore:
    """SQLite-backed breaker store; every save advances a durable version."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS market_breaker (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    state TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    changed_at TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK (version > 0)
                )"""
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        try:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute("PRAGMA synchronous=FULL")
            yield db
        finally:
            db.close()

    def save(self, snapshot: BreakerSnapshot) -> int:
        if not isinstance(snapshot.state, BreakerState):
            raise ValueError("invalid circuit-breaker state")
        if not snapshot.reason.strip():
            raise ValueError("circuit-breaker reason is required")
        if snapshot.changed_at.tzinfo is None or snapshot.changed_at.utcoffset() is None:
            raise ValueError("circuit-breaker timestamp must be timezone-aware")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT version FROM market_breaker WHERE id = 1").fetchone()
            version = (row[0] if row else 0) + 1
            db.execute(
                """INSERT INTO market_breaker VALUES (1, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET state=excluded.state,
                   reason=excluded.reason, changed_at=excluded.changed_at,
                   version=excluded.version""",
                (snapshot.state.value, snapshot.reason, snapshot.changed_at.isoformat(), version),
            )
            db.commit()
            return version

    def load(self) -> tuple[BreakerSnapshot, int] | None:
        with self._connect() as db:
            rows = db.execute(
                "SELECT state, reason, changed_at, version FROM market_breaker WHERE id = 1"
            ).fetchall()
        if not rows:
            return None
        state, reason, changed_at, version = rows[0]
        try:
            timestamp = datetime.fromisoformat(changed_at)
            snapshot = BreakerSnapshot(BreakerState(state), reason, timestamp)
            if (
                timestamp.tzinfo is None or timestamp.utcoffset() is None
                or not reason or version < 1
            ):
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise ValueError("corrupt circuit-breaker state; recovery must fail closed") from exc
        return snapshot, version
