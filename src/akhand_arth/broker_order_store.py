"""Durable broker order outbox and deduplicated event inbox.

The outbox deliberately never retries an ambiguous submit automatically:
after a timeout, the broker may have accepted the order. Reconcile by
idempotency key/client order ID before any resubmission.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from akhand_arth.broker_order_lifecycle import NormalizedOrder, OrderStatus


class OrderTransportStoreError(RuntimeError):
    """Durable order transport state rejected an operation."""


@dataclass(frozen=True)
class OutboxRecord:
    client_order_id: str
    idempotency_key: str
    payload_json: str
    state: str
    created_at: datetime
    updated_at: datetime
    attempt_count: int


@dataclass(frozen=True)
class InboxResult:
    accepted: bool
    duplicate: bool
    event_id: str


class SQLiteBrokerOrderStore:
    """File-backed durable outbox/inbox with atomic claims and event dedupe."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("broker order store requires a file-backed SQLite database")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_order_outbox (
                    client_order_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    broker_order_id TEXT,
                    last_error TEXT
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_order_inbox (
                    event_id TEXT PRIMARY KEY,
                    client_order_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    received_at TEXT NOT NULL
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, order: NormalizedOrder, *, now: datetime) -> OutboxRecord:
        self._aware(now)
        if order.status is not OrderStatus.CREATED:
            raise OrderTransportStoreError("only a newly created order can be enqueued")
        payload = json.dumps(
            {
                "client_order_id": order.client_order_id,
                "idempotency_key": order.idempotency_key,
                "instrument_id": order.instrument_id,
                "side": order.side,
                "quantity": order.quantity,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        try:
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """INSERT INTO broker_order_outbox
                    (client_order_id, idempotency_key, payload_json, state, created_at, updated_at)
                    VALUES (?, ?, ?, 'pending', ?, ?)""",
                    (
                        order.client_order_id,
                        order.idempotency_key,
                        payload,
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise OrderTransportStoreError(
                "client order ID or idempotency key already exists"
            ) from exc
        return self.get_outbox(order.client_order_id)

    def claim(self, client_order_id: str, *, now: datetime) -> OutboxRecord:
        """Claim once. Claimed rows are never silently returned to pending on restart."""
        self._aware(now)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                """UPDATE broker_order_outbox
                SET state='claimed', attempt_count=attempt_count+1, updated_at=?
                WHERE client_order_id=? AND state='pending'""",
                (now.isoformat(), client_order_id),
            )
            if cursor.rowcount != 1:
                raise OrderTransportStoreError("order is not pending or was already claimed")
        return self.get_outbox(client_order_id)

    def mark_submitted(
        self, client_order_id: str, *, broker_order_id: str, now: datetime
    ) -> OutboxRecord:
        self._aware(now)
        if not broker_order_id.strip():
            raise OrderTransportStoreError("broker order ID is required")
        return self._transition(
            client_order_id,
            expected="claimed",
            state="submitted",
            now=now,
            broker_order_id=broker_order_id,
        )

    def mark_unknown(self, client_order_id: str, *, reason: str, now: datetime) -> OutboxRecord:
        """Record ambiguous transport outcome; operator/broker reconciliation is required."""
        self._aware(now)
        if not reason.strip():
            raise OrderTransportStoreError("unknown outcome reason is required")
        return self._transition(
            client_order_id,
            expected="claimed",
            state="unknown",
            now=now,
            last_error=reason,
        )

    def _transition(
        self,
        client_order_id: str,
        *,
        expected: str,
        state: str,
        now: datetime,
        broker_order_id: str | None = None,
        last_error: str | None = None,
    ) -> OutboxRecord:
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE broker_order_outbox
                SET state=?, updated_at=?, broker_order_id=COALESCE(?, broker_order_id),
                    last_error=?
                WHERE client_order_id=? AND state=?""",
                (state, now.isoformat(), broker_order_id, last_error, client_order_id, expected),
            )
            if cursor.rowcount != 1:
                raise OrderTransportStoreError("invalid or repeated outbox state transition")
        return self.get_outbox(client_order_id)

    def get_outbox(self, client_order_id: str) -> OutboxRecord:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM broker_order_outbox WHERE client_order_id=?",
                (client_order_id,),
            ).fetchone()
        if row is None:
            raise OrderTransportStoreError("outbox order not found")
        return OutboxRecord(
            client_order_id=row["client_order_id"],
            idempotency_key=row["idempotency_key"],
            payload_json=row["payload_json"],
            state=row["state"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            attempt_count=row["attempt_count"],
        )

    def receive_event(
        self,
        *,
        event_id: str,
        client_order_id: str,
        payload: dict,
        received_at: datetime,
    ) -> InboxResult:
        self._aware(received_at)
        if not event_id.strip() or not client_order_id.strip():
            raise OrderTransportStoreError("event and client order IDs are required")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with self._connect() as db:
            try:
                db.execute(
                    """INSERT INTO broker_order_inbox
                    (event_id, client_order_id, payload_json, received_at)
                    VALUES (?, ?, ?, ?)""",
                    (event_id, client_order_id, encoded, received_at.isoformat()),
                )
            except sqlite3.IntegrityError:
                existing = db.execute(
                    "SELECT client_order_id, payload_json FROM broker_order_inbox WHERE event_id=?",
                    (event_id,),
                ).fetchone()
                if existing is None or (
                    existing["client_order_id"] != client_order_id
                    or existing["payload_json"] != encoded
                ):
                    raise OrderTransportStoreError(
                        "event ID was reused with different event content"
                    ) from None
                return InboxResult(accepted=False, duplicate=True, event_id=event_id)
        return InboxResult(accepted=True, duplicate=False, event_id=event_id)

    @staticmethod
    def _aware(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise OrderTransportStoreError("timestamp must be timezone-aware")
