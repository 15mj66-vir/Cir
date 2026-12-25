"""Durable SQLite outbox for audit events.

Enqueue events inside the caller's paper-state transaction. Delivery is at-least-once:
consumers must be idempotent by event_id before acknowledging an item.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4


class AuditOutboxError(RuntimeError):
    """The durable audit outbox cannot safely process an event."""


class SqliteAuditOutbox:
    """Transactional enqueue plus leased, retryable delivery over a shared connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_outbox (
                event_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                lease_until TEXT,
                delivered_at TEXT,
                last_error TEXT
            )
            """
        )

    @property
    def connection(self) -> sqlite3.Connection:
        """The shared SQLite connection used for atomic paper/audit writes."""
        return self._db

    def enqueue_in_transaction(
        self, event: dict[str, Any], *, event_id: str | None = None,
        created_at: datetime | None = None,
    ) -> str:
        """Persist an event without committing the caller's transaction."""
        if not self._db.in_transaction:
            raise AuditOutboxError("an active caller-owned transaction is required")
        identifier = event_id or str(uuid4())
        if not identifier.strip():
            raise AuditOutboxError("event_id is required")
        stamp = created_at or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("created_at must be timezone-aware")
        try:
            payload = json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise AuditOutboxError("audit event must be finite JSON data") from exc
        try:
            self._db.execute(
                "INSERT INTO audit_outbox(event_id,payload,created_at) VALUES(?,?,?)",
                (identifier, payload, stamp.isoformat()),
            )
        except sqlite3.IntegrityError as exc:
            raise AuditOutboxError("duplicate audit event_id") from exc
        return identifier

    def claim(self, *, limit: int = 100, now: datetime | None = None,
              lease: timedelta = timedelta(seconds=30)) -> list[dict[str, Any]]:
        """Lease undelivered events atomically; expired leases are reclaimable."""
        if limit < 1 or lease <= timedelta(0):
            raise AuditOutboxError("limit and lease must be positive")
        stamp = now or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("claim time must be timezone-aware")
        until = (stamp + lease).isoformat()
        if self._db.in_transaction:
            raise AuditOutboxError("claim cannot run inside another transaction")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            rows = self._db.execute(
                "SELECT event_id,payload,attempts FROM audit_outbox "
                "WHERE delivered_at IS NULL AND (lease_until IS NULL OR lease_until <= ?) "
                "ORDER BY created_at,event_id LIMIT ?",
                (stamp.isoformat(), limit),
            ).fetchall()
            for event_id, _payload, _attempts in rows:
                self._db.execute(
                    "UPDATE audit_outbox SET lease_until=?, attempts=attempts+1 "
                    "WHERE event_id=? AND delivered_at IS NULL",
                    (until, event_id),
                )
            self._db.execute("COMMIT")
        except Exception:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise
        try:
            return [
                {"event_id": event_id, "event": json.loads(payload), "attempts": attempts + 1}
                for event_id, payload, attempts in rows
            ]
        except (json.JSONDecodeError, TypeError) as exc:
            raise AuditOutboxError("stored audit event is corrupt") from exc

    def acknowledge(self, event_id: str, *, delivered_at: datetime | None = None) -> None:
        stamp = delivered_at or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("delivered_at must be timezone-aware")
        cursor = self._db.execute(
            "UPDATE audit_outbox SET delivered_at=?, lease_until=NULL, last_error=NULL "
            "WHERE event_id=? AND delivered_at IS NULL AND lease_until IS NOT NULL",
            (stamp.isoformat(), event_id),
        )
        if cursor.rowcount != 1:
            raise AuditOutboxError("unknown or already acknowledged audit event")

    def release(self, event_id: str, error: str) -> None:
        """Release a failed delivery for retry without losing its durable payload."""
        self._db.execute(
            "UPDATE audit_outbox SET lease_until=NULL,last_error=? "
            "WHERE event_id=? AND delivered_at IS NULL",
            (error[:500], event_id),
        )

    def pending_count(self) -> int:
        row = self._db.execute(
            "SELECT COUNT(*) FROM audit_outbox WHERE delivered_at IS NULL"
        ).fetchone()
        return int(row[0])
