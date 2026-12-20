"""SQLite-backed execution lease with monotonic fencing tokens."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


class ExecutionLeaseDenied(PermissionError):
    """Another coordinator owns the execution lease or the lease is invalid."""


@dataclass(frozen=True)
class ExecutionLease:
    owner_id: str
    fencing_token: int
    expires_at: datetime


class SQLiteExecutionLease:
    """Single-database, single-host lease; fencing is checked at ledger commit."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("file-backed execution lease database required")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS execution_lease (
                    singleton_id INTEGER PRIMARY KEY CHECK(singleton_id=1),
                    owner_id TEXT,
                    fencing_token INTEGER NOT NULL,
                    expires_at TEXT
                )"""
            )
            db.execute(
                "INSERT OR IGNORE INTO execution_lease VALUES (1,NULL,0,NULL)"
            )

    def _connect(self):
        return sqlite3.connect(self.database_path, timeout=15)

    def acquire(
        self, *, owner_id: str, now: datetime, ttl: timedelta
    ) -> ExecutionLease:
        if not owner_id.strip():
            raise ValueError("owner_id is required")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("lease clock must be timezone-aware")
        if ttl.total_seconds() <= 0:
            raise ValueError("lease ttl must be positive")
        expires_at = now + ttl
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT owner_id,fencing_token,expires_at FROM execution_lease "
                "WHERE singleton_id=1"
            ).fetchone()
            current_expiry = datetime.fromisoformat(row[2]) if row[2] else None
            if (
                row[0] is not None
                and row[0] != owner_id
                and current_expiry is not None
                and current_expiry > now
            ):
                raise ExecutionLeaseDenied("another coordinator holds the execution lease")
            token = row[1] + 1
            db.execute(
                "UPDATE execution_lease SET owner_id=?,fencing_token=?,expires_at=? "
                "WHERE singleton_id=1",
                (owner_id, token, expires_at.isoformat()),
            )
        return ExecutionLease(owner_id, token, expires_at)


    def renew(
        self, *, lease: ExecutionLease, now: datetime, ttl: timedelta
    ) -> ExecutionLease:
        """Extend a still-live lease without changing its fencing token."""
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("lease renewal time must be timezone-aware")
        if ttl.total_seconds() <= 0:
            raise ValueError("lease ttl must be positive")
        expires_at = now + ttl
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT owner_id,fencing_token,expires_at FROM execution_lease "
                "WHERE singleton_id=1"
            ).fetchone()
            current_expiry = datetime.fromisoformat(row[2]) if row and row[2] else None
            if (
                row is None
                or row[0] != lease.owner_id
                or row[1] != lease.fencing_token
                or current_expiry is None
                or current_expiry <= now
            ):
                raise ExecutionLeaseDenied("cannot renew an expired or superseded lease")
            db.execute(
                "UPDATE execution_lease SET expires_at=? WHERE singleton_id=1 "
                "AND owner_id=? AND fencing_token=?",
                (expires_at.isoformat(), lease.owner_id, lease.fencing_token),
            )
        return ExecutionLease(lease.owner_id, lease.fencing_token, expires_at)

    def current(self) -> ExecutionLease | None:
        """Return persisted owner/token/expiry for diagnostics and restart recovery."""
        with self._connect() as db:
            row = db.execute(
                "SELECT owner_id,fencing_token,expires_at FROM execution_lease "
                "WHERE singleton_id=1"
            ).fetchone()
        if row is None or row[0] is None or row[2] is None:
            return None
        return ExecutionLease(row[0], row[1], datetime.fromisoformat(row[2]))

    def release(self, *, lease: ExecutionLease, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("lease release time must be timezone-aware")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE execution_lease SET owner_id=NULL,expires_at=? "
                "WHERE singleton_id=1 AND owner_id=? AND fencing_token=?",
                (now.isoformat(), lease.owner_id, lease.fencing_token),
            )

    @staticmethod
    def validate_in_transaction(
        db: sqlite3.Connection,
        *,
        owner_id: str,
        fencing_token: int,
        now: datetime,
    ) -> None:
        row = db.execute(
            "SELECT owner_id,fencing_token,expires_at FROM execution_lease "
            "WHERE singleton_id=1"
        ).fetchone()
        expiry = datetime.fromisoformat(row[2]) if row and row[2] else None
        if (
            row is None
            or row[0] != owner_id
            or row[1] != fencing_token
            or expiry is None
            or expiry <= now
        ):
            raise ExecutionLeaseDenied("execution lease lost or fencing token is stale")
