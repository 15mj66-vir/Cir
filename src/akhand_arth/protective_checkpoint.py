"""Durable recovery checkpoint history."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


class SQLiteProtectiveCheckpoint:
    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS protective_checkpoint (
                    version INTEGER PRIMARY KEY CHECK (version > 0),
                    checked_at TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK (outcome IN ('OK', 'DEGRADED'))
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

    def record(self, *, checked_at: datetime, outcome: str) -> int:
        if checked_at.tzinfo is None or checked_at.utcoffset() is None:
            raise ValueError("checkpoint timestamp must be timezone-aware")
        if outcome not in {"OK", "DEGRADED"}:
            raise ValueError("unsupported checkpoint outcome")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT COALESCE(MAX(version), 0) FROM protective_checkpoint"
            ).fetchone()
            version = row[0] + 1
            db.execute(
                "INSERT INTO protective_checkpoint VALUES (?, ?, ?)",
                (version, checked_at.isoformat(), outcome),
            )
            db.commit()
            return version

    def latest(self) -> tuple[datetime, str, int] | None:
        with self._connect() as db:
            rows = db.execute(
                """SELECT checked_at, outcome, version FROM protective_checkpoint
                   ORDER BY version DESC LIMIT 1"""
            ).fetchall()
        if not rows:
            return None
        try:
            checked_at = datetime.fromisoformat(rows[0][0])
            outcome, version = rows[0][1], rows[0][2]
            if checked_at.tzinfo is None or checked_at.utcoffset() is None:
                raise ValueError
            if outcome not in {"OK", "DEGRADED"} or version < 1:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise ValueError("corrupt protective checkpoint; recovery must fail closed") from exc
        return checked_at, outcome, version
