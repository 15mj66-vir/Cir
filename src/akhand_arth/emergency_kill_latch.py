"""Independent durable emergency kill latch for paper execution.

Use a dedicated SQLite file/connection so an audit/state transaction rollback
cannot clear the protective latch. This is not a substitute for an external
hardware or broker-side kill control when those systems are introduced.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


class EmergencyKillLatch:
    """Persist a single fail-closed kill state in a dedicated SQLite database."""

    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA journal_mode=WAL")
        existing = self._db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='emergency_kill_latch'"
        ).fetchone()
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS emergency_kill_latch (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                tripped INTEGER NOT NULL CHECK (tripped IN (0, 1)),
                actor TEXT NOT NULL,
                reason TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )
            """
        )
        # Initialise only a genuinely new database. An existing table with a
        # missing singleton row is corruption and must never silently clear a kill.
        if existing is None:
            self._db.execute(
                "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
                "VALUES(1,0,'system','initialised')"
            )

    @property
    def tripped(self) -> bool:
        integrity = self._db.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("emergency kill latch integrity check failed")
        row = self._db.execute(
            "SELECT tripped FROM emergency_kill_latch WHERE id=1"
        ).fetchone()
        if row is None:
            raise RuntimeError("emergency kill latch record is missing")
        if row[0] not in (0, 1):
            raise RuntimeError("emergency kill latch value is corrupt")
        return bool(row[0])

    def trip(self, actor: str, reason: str) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("kill actor is required")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("kill reason is required")
        cursor = self._db.execute(
            "UPDATE emergency_kill_latch SET tripped=1, actor=?, reason=?, "
            "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=1",
            (actor, reason),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("emergency kill latch record is missing")

    def reset(self, actor: str) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("resume actor is required")
        cursor = self._db.execute(
            "UPDATE emergency_kill_latch SET tripped=0, actor=?, reason='explicit resume', "
            "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=1",
            (actor,),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("emergency kill latch record is missing")

    def close(self) -> None:
        self._db.close()
