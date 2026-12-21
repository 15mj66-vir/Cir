"""Durable single-node checkpoint for supervised paper protective service."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


class ProtectiveCheckpointError(ValueError):
    "Raised for invalid checkpoint operations."

@dataclass(frozen=True)
class ProtectiveCheckpoint:
    last_cycle_at: datetime | None
    last_outcome: str | None
    consecutive_healthy_cycles: int
    recovery_required: bool
    state_version: int = 0

class SQLiteProtectiveCheckpoint:
    """Persists service progress across restarts; not a distributed lease/lock."""
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ProtectiveCheckpointError("file-backed checkpoint database required")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS protective_checkpoint (
                singleton_id INTEGER PRIMARY KEY CHECK(singleton_id = 1),
                last_cycle_at TEXT, last_outcome TEXT,
                consecutive_healthy_cycles INTEGER NOT NULL,
                recovery_required INTEGER NOT NULL, state_version INTEGER NOT NULL DEFAULT 0)""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(protective_checkpoint)")}
            if "state_version" not in columns:
                db.execute(
                    "ALTER TABLE protective_checkpoint "
                    "ADD COLUMN state_version INTEGER NOT NULL DEFAULT 0"
                )
            db.execute(
                "INSERT OR IGNORE INTO protective_checkpoint("
                "singleton_id,last_cycle_at,last_outcome,consecutive_healthy_cycles,"
                "recovery_required,state_version) VALUES (1,NULL,NULL,0,1,0)"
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

    def load(self) -> ProtectiveCheckpoint:
        with self._connect() as db:
            row = db.execute(
                "SELECT last_cycle_at,last_outcome,consecutive_healthy_cycles,"
                "recovery_required,state_version FROM protective_checkpoint "
                "WHERE singleton_id=1"
            ).fetchone()
        last_at = datetime.fromisoformat(row[0]) if row[0] else None
        return ProtectiveCheckpoint(last_at, row[1], row[2], bool(row[3]), row[4])
    def record(
        self,
        *,
        checked_at: datetime,
        outcome: str,
        recovery_cycles_required: int = 2,
        max_gap: timedelta = timedelta(seconds=5),
    ) -> ProtectiveCheckpoint:
        if checked_at.tzinfo is None or checked_at.utcoffset() is None:
            raise ProtectiveCheckpointError("checked_at must be timezone-aware")
        if recovery_cycles_required < 1 or max_gap.total_seconds() <= 0:
            raise ProtectiveCheckpointError("invalid recovery policy")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT last_cycle_at,consecutive_healthy_cycles,"
                "recovery_required,state_version FROM protective_checkpoint "
                "WHERE singleton_id=1"
            ).fetchone()
            previous = datetime.fromisoformat(row[0]) if row[0] else None
            count, recovery, version = row[1], bool(row[2]), row[3]
            if previous is not None and checked_at < previous:
                raise ProtectiveCheckpointError("checkpoint time cannot move backwards")
            if previous is not None and checked_at - previous > max_gap:
                count, recovery = 0, True
            if outcome == "OK":
                count += 1
                if count >= recovery_cycles_required:
                    recovery = False
            else:
                count, recovery = 0, True
            db.execute(
                "UPDATE protective_checkpoint SET last_cycle_at=?,last_outcome=?,"
                "consecutive_healthy_cycles=?,recovery_required=?,state_version=? "
                "WHERE singleton_id=1",
                (checked_at.isoformat(), outcome, count, int(recovery), version + 1),
            )
        # Return what this call wrote; a fresh read could show another writer's version.
        return ProtectiveCheckpoint(checked_at, outcome, count, recovery, version + 1)
