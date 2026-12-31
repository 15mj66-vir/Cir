"""Durable SQLite audit-event outbox primitive.

The outbox stores event intent in the same database as paper state. Call
enqueue_in_transaction() inside the caller's existing SqliteStore transaction.
Delivery is at-least-once: consumers must make the sink idempotent by event_id.
This module does not itself append to the JSONL audit file or claim cross-store
atomicity.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


class AuditOutboxError(ValueError):
    """An outbox operation cannot be completed safely."""


def _reject_non_finite_constant(value: str) -> None:
    """Reject JavaScript-style NaN/Infinity tokens in persisted JSON."""
    raise ValueError(f"non-finite JSON constant: {value}")


def _finite_json_float(value: str) -> float:
    """Reject valid-looking exponents that overflow to infinity when decoded."""
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("non-finite JSON number")
    return parsed


def _unique_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON keys instead of silently keeping the last value."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


@dataclass(frozen=True)
class OutboxEvent:
    event_id: str
    payload: dict[str, Any]
    created_at: str
    attempts: int


class SqliteAuditOutbox:
    """SQLite-backed, restart-safe event-intent queue using a shared connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        if connection.in_transaction:
            raise AuditOutboxError(
                "outbox schema initialization requires an idle connection"
            )
        self._db = connection
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS audit_outbox (
                event_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                delivered_at TEXT,
                attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                last_error TEXT
            )"""
        )
        rows = list(self._db.execute("PRAGMA table_info(audit_outbox)"))
        columns = {row[1] for row in rows}
        required = {"event_id", "payload", "created_at", "delivered_at", "attempts", "last_error"}
        by_name = {row[1]: row for row in rows}
        schema_row = self._db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'audit_outbox'"
        ).fetchone()
        schema_sql = schema_row[0] if schema_row else ""
        has_single_event_id_primary_key = (
            columns == required
            and by_name["event_id"][5] == 1
            and sum(row[5] > 0 for row in rows) == 1
        )
        required_columns_are_not_null = all(
            by_name[name][3] == 1 for name in ("payload", "created_at", "attempts")
        ) if columns == required else False
        has_attempts_default = columns == required and by_name["attempts"][4] == "0"
        has_nonnegative_attempts_check = bool(
            re.search(r"CHECK\s*\(\s*attempts\s*>=\s*0\s*\)", schema_sql, re.IGNORECASE)
        )
        if not (
            has_single_event_id_primary_key
            and required_columns_are_not_null
            and has_attempts_default
            and has_nonnegative_attempts_check
        ):
            raise AuditOutboxError("audit outbox schema is corrupt or incompatible")

    def enqueue_in_transaction(
        self, event_id: str, payload: dict[str, Any], *, created_at: datetime | None = None
    ) -> None:
        """Persist event intent without committing the caller's state transaction."""
        if not self._db.in_transaction:
            raise AuditOutboxError("an active caller-owned transaction is required")
        if not isinstance(event_id, str) or not event_id.strip():
            raise AuditOutboxError("event_id is required")
        if not isinstance(payload, dict):
            raise AuditOutboxError("event payload must be an object")
        stamp = created_at if created_at is not None else datetime.now(UTC)
        if not isinstance(stamp, datetime):
            raise AuditOutboxError("event timestamp must be a datetime")
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("event timestamp must be timezone-aware")
        try:
            body = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise AuditOutboxError("event payload must be finite JSON data") from exc
        existing = self._db.execute(
            "SELECT payload FROM audit_outbox WHERE event_id = ?", (event_id,)
        ).fetchone()
        if existing:
            if existing[0] != body:
                raise AuditOutboxError("event_id is already bound to a different payload")
            return
        self._db.execute(
            "INSERT INTO audit_outbox(event_id, payload, created_at) VALUES (?, ?, ?)",
            (event_id, body, stamp.astimezone(UTC).isoformat()),
        )

    def pending(self, limit: int = 100) -> list[OutboxEvent]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise AuditOutboxError("limit must be an integer between 1 and 1000")
        rows = self._db.execute(
            """SELECT event_id, payload, created_at, attempts
               FROM audit_outbox WHERE delivered_at IS NULL
               ORDER BY created_at, event_id LIMIT ?""",
            (limit,),
        ).fetchall()
        events: list[OutboxEvent] = []
        try:
            for event_id, raw_payload, created_at, attempts in rows:
                payload = json.loads(
                    raw_payload,
                    object_pairs_hook=_unique_object_pairs,
                    parse_constant=_reject_non_finite_constant,
                    parse_float=_finite_json_float,
                )
                if not isinstance(payload, dict):
                    raise AuditOutboxError("stored audit outbox payload is corrupt")
                if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0:
                    raise AuditOutboxError("stored audit outbox attempt count is corrupt")
                events.append(OutboxEvent(event_id, payload, created_at, attempts))
        except AuditOutboxError:
            raise
        except (ValueError, TypeError) as exc:
            raise AuditOutboxError("stored audit outbox payload is corrupt") from exc
        return events

    def record_delivery_attempt(self, event_id: str, error: str | None = None) -> None:
        """Record an attempt; leave the event pending until mark_delivered succeeds."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise AuditOutboxError("event_id is required")
        if error is not None and not isinstance(error, str):
            raise AuditOutboxError("delivery error must be text or None")
        safe_error = error[:500] if error is not None else None
        cursor = self._db.execute(
            """UPDATE audit_outbox
               SET attempts = attempts + 1, last_error = ?
               WHERE event_id = ? AND delivered_at IS NULL""",
            (safe_error, event_id),
        )
        if cursor.rowcount != 1:
            raise AuditOutboxError("pending outbox event was not found")

    def mark_delivered(self, event_id: str, *, delivered_at: datetime | None = None) -> None:
        if not isinstance(event_id, str) or not event_id.strip():
            raise AuditOutboxError("event_id is required")
        stamp = delivered_at or datetime.now(UTC)
        if not isinstance(stamp, datetime):
            raise AuditOutboxError("delivery timestamp must be a datetime")
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise AuditOutboxError("delivery timestamp must be timezone-aware")
        cursor = self._db.execute(
            """UPDATE audit_outbox SET delivered_at = ?, last_error = NULL
               WHERE event_id = ? AND delivered_at IS NULL""",
            (stamp.astimezone(UTC).isoformat(), event_id),
        )
        if cursor.rowcount != 1:
            raise AuditOutboxError("pending outbox event was not found")

    @property
    def connection(self) -> sqlite3.Connection:
        """Expose the borrowed connection for identity checks at integration boundaries."""
        return self._db

    def close(self) -> None:
        """The connection is borrowed; ownership remains with the caller."""
        return None
