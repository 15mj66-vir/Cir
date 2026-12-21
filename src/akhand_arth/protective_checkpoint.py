"""Durable protective-recovery checkpoint state with monotonic versions."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path


class SQLiteProtectiveCheckpoint:
    """Require two consecutive healthy checkpoints after a degraded cycle."""

    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS protective_checkpoint (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                checked_at TEXT NOT NULL,
                outcome TEXT NOT NULL,
                version INTEGER NOT NULL,
                consecutive_ok INTEGER NOT NULL,
                recovery_required INTEGER NOT NULL
            )"""
        )

    def record(self, checked_at: datetime, outcome: str) -> int:
        if checked_at.tzinfo is None or checked_at.utcoffset() is None:
            raise ValueError("checkpoint timestamp must be timezone-aware")
        if not outcome or not outcome.strip():
            raise ValueError("checkpoint outcome is required")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                """SELECT version, consecutive_ok, recovery_required
                   FROM protective_checkpoint WHERE id = 1"""
            ).fetchone()
            version = (row[0] if row else 0) + 1
            previous_ok = row[1] if row else 0
            previous_required = row[2] if row else 1
            if outcome == "OK":
                consecutive_ok = previous_ok + 1
                recovery_required = 0 if consecutive_ok >= 2 else previous_required
            else:
                consecutive_ok = 0
                recovery_required = 1
            self._db.execute(
                """INSERT OR REPLACE INTO protective_checkpoint
                   (id, checked_at, outcome, version, consecutive_ok, recovery_required)
                   VALUES (1, ?, ?, ?, ?, ?)""",
                (checked_at.isoformat(), outcome, version, consecutive_ok, recovery_required),
            )
            self._db.execute("COMMIT")
            return version
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def status(self) -> tuple[bool, int] | None:
        row = self._db.execute(
            """SELECT outcome, version, consecutive_ok, recovery_required
               FROM protective_checkpoint WHERE id = 1"""
        ).fetchone()
        if row is None:
            return None
        outcome, version, consecutive_ok, recovery_required = row
        ready = outcome == "OK" and consecutive_ok >= 2 and not recovery_required
        return ready, version

    def close(self) -> None:
        self._db.close()
