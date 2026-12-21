"""Durable, versioned SQLite state for the market-data circuit breaker."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class BreakerState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class BreakerSnapshot:
    state: BreakerState
    reason: str
    changed_at: datetime


class SQLiteCircuitBreakerStore:
    """Persist every breaker transition with a monotonic version."""

    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS market_breaker (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                state TEXT NOT NULL,
                reason TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                version INTEGER NOT NULL
            )"""
        )

    def save(self, snapshot: BreakerSnapshot) -> int:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT version FROM market_breaker WHERE id = 1"
            ).fetchone()
            version = (row[0] if row else 0) + 1
            self._db.execute(
                """INSERT OR REPLACE INTO market_breaker
                   (id, state, reason, changed_at, version) VALUES (1, ?, ?, ?, ?)""",
                (snapshot.state.value, snapshot.reason, snapshot.changed_at.isoformat(), version),
            )
            self._db.execute("COMMIT")
            return version
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def load(self) -> tuple[BreakerSnapshot, int] | None:
        row = self._db.execute(
            "SELECT state, reason, changed_at, version FROM market_breaker WHERE id = 1"
        ).fetchone()
        if row is None:
            return None
        return BreakerSnapshot(BreakerState(row[0]), row[1], datetime.fromisoformat(row[2])), row[3]

    def close(self) -> None:
        self._db.close()
