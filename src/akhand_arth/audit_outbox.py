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


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate keys in persisted JSON instead of silently taking the last value."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


class AuditOutboxError(RuntimeError):
    """The durable audit outbox cannot safely process an event."""


class SqliteAuditOutbox:
    """Transactional enqueue plus fenced, leased delivery over a shared connection."""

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
                lease_token TEXT,
                delivered_at TEXT,
                last_error TEXT
            )
            """
        )
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(audit_outbox)")}
        required = {
            "event_id", "payload", "created_at", "attempts", "lease_until",
            "lease_token", "delivered_at", "last_error",
        }
        legacy = required - {"lease_token"}
        if columns == legacy:
            self._db.execute("ALTER TABLE audit_outbox ADD COLUMN lease_token TEXT")
            columns.add("lease_token")
        if columns != required:
            raise AuditOutboxError("audit outbox schema is incompatible or corrupt")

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
        if not isinstance(event, dict):
            raise AuditOutboxError("audit event must be a JSON object")
        identifier = event_id if event_id is not None else str(uuid4())
        if not isinstance(identifier, str) or not identifier.strip():
            raise AuditOutboxError("event_id is required")
        stamp = created_at if created_at is not None else datetime.now(UTC)
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("created_at must be a timezone-aware datetime")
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

    @staticmethod
    def _decode_event(payload: str, event_id: str) -> dict[str, Any]:
        try:
            event = json.loads(payload, object_pairs_hook=_unique_json_object)
        except (json.JSONDecodeError, TypeError, ValueError, RecursionError) as exc:
            raise AuditOutboxError(f"stored audit event is corrupt: {event_id}") from exc
        if not isinstance(event, dict):
            raise AuditOutboxError(f"stored audit event is corrupt: {event_id} (not an object)")
        return event

    def claim(self, *, limit: int = 100, now: datetime | None = None,
              lease: timedelta = timedelta(seconds=30)) -> list[dict[str, Any]]:
        """Lease undelivered events with a fresh fencing token for each claim."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise AuditOutboxError("limit must be an integer between 1 and 1000")
        if not isinstance(lease, timedelta) or lease <= timedelta(0):
            raise AuditOutboxError("lease must be a positive timedelta")
        stamp = now if now is not None else datetime.now(UTC)
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("claim time must be a timezone-aware datetime")
        until = (stamp + lease).isoformat()
        if self._db.in_transaction:
            raise AuditOutboxError("claim cannot run inside another transaction")
        self._db.execute("BEGIN IMMEDIATE")
        claimed: list[tuple[str, str, int, str]] = []
        try:
            rows = self._db.execute(
                "SELECT event_id,payload,attempts FROM audit_outbox "
                "WHERE delivered_at IS NULL AND (lease_until IS NULL OR lease_until <= ?) "
                "ORDER BY created_at,rowid LIMIT ?",
                (stamp.isoformat(), limit),
            ).fetchall()
            for event_id, payload, attempts in rows:
                token = str(uuid4())
                cursor = self._db.execute(
                    "UPDATE audit_outbox SET lease_until=?, lease_token=?, attempts=attempts+1 "
                    "WHERE event_id=? AND delivered_at IS NULL "
                    "AND (lease_until IS NULL OR lease_until <= ?)",
                    (until, token, event_id, stamp.isoformat()),
                )
                if cursor.rowcount == 1:
                    claimed.append((event_id, payload, attempts + 1, token))
            decoded = [
                {
                    "event_id": event_id,
                    "event": self._decode_event(payload, event_id),
                    "attempts": attempts,
                    "lease_token": token,
                }
                for event_id, payload, attempts, token in claimed
            ]
            self._db.execute("COMMIT")
        except AuditOutboxError:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise
        except (json.JSONDecodeError, TypeError, ValueError, RecursionError) as exc:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise AuditOutboxError("stored audit event is corrupt") from exc
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise
        return decoded

    def acknowledge(
        self, event_id: str, *, lease_token: str,
        delivered_at: datetime | None = None, now: datetime | None = None,
    ) -> None:
        if not isinstance(event_id, str) or not event_id.strip():
            raise AuditOutboxError("event_id is required")
        if not isinstance(lease_token, str) or not lease_token.strip():
            raise AuditOutboxError("lease_token is required")
        stamp = delivered_at if delivered_at is not None else datetime.now(UTC)
        checked_at = now if now is not None else datetime.now(UTC)
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("delivered_at must be a timezone-aware datetime")
        if (
            not isinstance(checked_at, datetime)
            or checked_at.tzinfo is None
            or checked_at.utcoffset() is None
        ):
            raise AuditOutboxError("acknowledgement time must be a timezone-aware datetime")
        cursor = self._db.execute(
            "UPDATE audit_outbox SET delivered_at=?, lease_until=NULL, lease_token=NULL, "
            "last_error=NULL WHERE event_id=? AND delivered_at IS NULL AND lease_token=? "
            "AND lease_until>?",
            (stamp.isoformat(), event_id, lease_token, checked_at.isoformat()),
        )
        if cursor.rowcount != 1:
            raise AuditOutboxError(
                "unknown, stale, or already acknowledged audit lease "
                "(expired or invalid)"
            )

    def release(
        self, event_id: str, lease_token: str, error: str, *,
        now: datetime | None = None,
    ) -> None:
        """Release only an unexpired current lease; stale workers cannot release newer leases."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise AuditOutboxError("event_id is required")
        if not isinstance(lease_token, str) or not lease_token.strip():
            raise AuditOutboxError("lease_token is required")
        if not isinstance(error, str):
            raise AuditOutboxError("release error must be text")
        checked_at = now if now is not None else datetime.now(UTC)
        if (
            not isinstance(checked_at, datetime)
            or checked_at.tzinfo is None
            or checked_at.utcoffset() is None
        ):
            raise AuditOutboxError("release time must be a timezone-aware datetime")
        cursor = self._db.execute(
            "UPDATE audit_outbox SET lease_until=NULL,lease_token=NULL,last_error=? "
            "WHERE event_id=? AND delivered_at IS NULL AND lease_token=? AND lease_until>?",
            (error[:500], event_id, lease_token, checked_at.isoformat()),
        )
        if cursor.rowcount != 1:
            raise AuditOutboxError("unknown, expired, or stale audit lease")

    def snapshot(self) -> list[dict[str, Any]]:
        """Return a read-only, decoded view of every outbox row for reconciliation."""
        rows = self._db.execute(
            "SELECT event_id,payload,created_at,attempts,lease_until,lease_token,"
            "delivered_at,last_error FROM audit_outbox ORDER BY created_at,rowid"
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            (
                event_id, payload, created_at, attempts, lease_until,
                lease_token, delivered_at, last_error,
            ) = row
            event = self._decode_event(payload, event_id)
            result.append({
                "event_id": event_id,
                "event": event,
                "created_at": created_at,
                "attempts": attempts,
                "lease_until": lease_until,
                "lease_token": lease_token,
                "delivered_at": delivered_at,
                "last_error": last_error,
            })
        return result

    def pending_count(self) -> int:
        row = self._db.execute(
            "SELECT COUNT(*) FROM audit_outbox WHERE delivered_at IS NULL"
        ).fetchone()
        return int(row[0])
