"""Atomic broker event inbox + normalized order-state processor."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime

from akhand_arth.broker_order_lifecycle import (
    BrokerOrderError,
    BrokerOrderEvent,
    NormalizedOrder,
    OrderStatus,
    apply_broker_order_event,
)
from akhand_arth.broker_order_store import InboxResult, SQLiteBrokerOrderStore


class BrokerEventProcessingError(RuntimeError):
    """Broker event could not be committed with its corresponding order state."""


class SQLiteBrokerEventProcessor:
    """Atomically deduplicate a broker event and persist its reduced order state."""

    def __init__(self, store: SQLiteBrokerOrderStore) -> None:
        self.store = store
        with sqlite3.connect(store.database_path, timeout=10) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_order_state (
                    client_order_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_stream_cursor (
                    stream_id TEXT PRIMARY KEY,
                    last_sequence INTEGER NOT NULL CHECK(last_sequence >= 0),
                    updated_at TEXT NOT NULL
                )"""
            )
            inbox_columns = {
                row[1] for row in db.execute("PRAGMA table_info(broker_order_inbox)")
            }
            if "stream_id" not in inbox_columns:
                db.execute("ALTER TABLE broker_order_inbox ADD COLUMN stream_id TEXT")
            if "stream_sequence" not in inbox_columns:
                db.execute("ALTER TABLE broker_order_inbox ADD COLUMN stream_sequence INTEGER")

    def register_order(self, order: NormalizedOrder, *, now: datetime) -> None:
        self._aware(now)
        payload = self._encode_order(order)
        try:
            with sqlite3.connect(self.store.database_path, timeout=10) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT INTO broker_order_state(client_order_id, state_json, updated_at) "
                    "VALUES (?, ?, ?)",
                    (order.client_order_id, payload, now.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise BrokerEventProcessingError("order state already registered") from exc

    def apply_event(
        self,
        *,
        event_id: str,
        event: BrokerOrderEvent,
        received_at: datetime,
        stream_id: str | None = None,
        sequence: int | None = None,
    ) -> tuple[InboxResult, NormalizedOrder]:
        self._aware(received_at)
        if not event_id.strip():
            raise BrokerEventProcessingError("event ID is required")
        if (stream_id is None) != (sequence is None):
            raise BrokerEventProcessingError("stream ID and sequence must be supplied together")
        if stream_id is not None:
            if not stream_id.strip():
                raise BrokerEventProcessingError("stream ID is required")
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
                raise BrokerEventProcessingError("sequence must be a non-negative integer")
        payload = self._encode_event(event)
        try:
            with sqlite3.connect(self.store.database_path, timeout=10) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN IMMEDIATE")
                duplicate = db.execute(
                    "SELECT client_order_id, payload_json, stream_id, stream_sequence "
                    "FROM broker_order_inbox "
                    "WHERE event_id=?",
                    (event_id,),
                ).fetchone()
                if duplicate is not None:
                    if (
                        duplicate["client_order_id"] != event.client_order_id
                        or duplicate["payload_json"] != payload
                        or duplicate["stream_id"] != stream_id
                        or duplicate["stream_sequence"] != sequence
                    ):
                        raise BrokerEventProcessingError(
                            "event ID was reused with different event content"
                        )
                    state_row = db.execute(
                        "SELECT state_json FROM broker_order_state WHERE client_order_id=?",
                        (event.client_order_id,),
                    ).fetchone()
                    if state_row is None:
                        raise BrokerEventProcessingError("order state is missing")
                    return (
                        InboxResult(False, True, event_id),
                        self._decode_order(state_row["state_json"]),
                    )
                if stream_id is not None:
                    cursor_row = db.execute(
                        "SELECT last_sequence FROM broker_stream_cursor WHERE stream_id=?",
                        (stream_id,),
                    ).fetchone()
                    if cursor_row is None:
                        raise BrokerEventProcessingError("stream cursor is not initialized")
                    expected = cursor_row["last_sequence"] + 1
                    if sequence != expected:
                        kind = (
                            "duplicate or stale"
                            if sequence <= cursor_row["last_sequence"]
                            else "sequence gap"
                        )
                        raise BrokerEventProcessingError(
                            f"{kind}: expected sequence {expected}, received {sequence}"
                        )
                state_row = db.execute(
                    "SELECT state_json FROM broker_order_state WHERE client_order_id=?",
                    (event.client_order_id,),
                ).fetchone()
                if state_row is None:
                    raise BrokerEventProcessingError("order state is not registered")
                current = self._decode_order(state_row["state_json"])
                updated = apply_broker_order_event(current, event)
                db.execute(
                    "INSERT INTO broker_order_inbox "
                    "(event_id, client_order_id, payload_json, received_at, "
                    "stream_id, stream_sequence) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        event_id,
                        event.client_order_id,
                        payload,
                        received_at.isoformat(),
                        stream_id,
                        sequence,
                    ),
                )
                db.execute(
                    "UPDATE broker_order_state SET state_json=?, updated_at=? "
                    "WHERE client_order_id=?",
                    (self._encode_order(updated), received_at.isoformat(), event.client_order_id),
                )
                if stream_id is not None:
                    db.execute(
                        "UPDATE broker_stream_cursor SET last_sequence=?, updated_at=? "
                        "WHERE stream_id=?",
                        (sequence, received_at.isoformat(), stream_id),
                    )
        except BrokerOrderError as exc:
            raise BrokerEventProcessingError(str(exc)) from exc
        return InboxResult(True, False, event_id), updated

    def initialize_stream_cursor(
        self, stream_id: str, *, sequence: int, observed_at: datetime
    ) -> None:
        """Initialize from a trusted broker snapshot/reconciliation checkpoint."""
        self._aware(observed_at)
        if not stream_id.strip():
            raise BrokerEventProcessingError("stream ID is required")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise BrokerEventProcessingError("sequence must be a non-negative integer")
        try:
            with sqlite3.connect(self.store.database_path, timeout=10) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT INTO broker_stream_cursor(stream_id, last_sequence, updated_at) "
                    "VALUES (?, ?, ?)",
                    (stream_id, sequence, observed_at.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise BrokerEventProcessingError("stream cursor already initialized") from exc

    def get_stream_sequence(self, stream_id: str) -> int:
        with sqlite3.connect(self.store.database_path, timeout=10) as db:
            row = db.execute(
                "SELECT last_sequence FROM broker_stream_cursor WHERE stream_id=?",
                (stream_id,),
            ).fetchone()
        if row is None:
            raise BrokerEventProcessingError("stream cursor is not initialized")
        return int(row[0])

    def list_orders(self) -> tuple[NormalizedOrder, ...]:
        with sqlite3.connect(self.store.database_path, timeout=10) as db:
            rows = db.execute(
                "SELECT state_json FROM broker_order_state ORDER BY client_order_id"
            ).fetchall()
        return tuple(self._decode_order(row[0]) for row in rows)

    def reinitialize_stream_cursor(
        self,
        stream_id: str,
        *,
        sequence: int,
        observed_at: datetime,
        confirmed_by: str,
    ) -> None:
        """Explicit operator-confirmed cursor reset, recorded atomically with the update."""
        self._aware(observed_at)
        if not stream_id.strip() or not confirmed_by.strip():
            raise BrokerEventProcessingError("stream ID and operator identity are required")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise BrokerEventProcessingError("sequence must be a non-negative integer")
        with sqlite3.connect(self.store.database_path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT last_sequence FROM broker_stream_cursor WHERE stream_id=?",
                (stream_id,),
            ).fetchone()
            if row is None:
                raise BrokerEventProcessingError("stream cursor is not initialized")
            db.execute(
                "UPDATE broker_stream_cursor SET last_sequence=?, updated_at=? "
                "WHERE stream_id=?",
                (sequence, observed_at.isoformat(), stream_id),
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_stream_recovery_audit (
                    recovery_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stream_id TEXT NOT NULL,
                    previous_sequence INTEGER NOT NULL,
                    new_sequence INTEGER NOT NULL,
                    confirmed_by TEXT NOT NULL,
                    confirmed_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """INSERT INTO broker_stream_recovery_audit
                (stream_id, previous_sequence, new_sequence, confirmed_by, confirmed_at)
                VALUES (?, ?, ?, ?, ?)""",
                (stream_id, row[0], sequence, confirmed_by, observed_at.isoformat()),
            )

    def get_order(self, client_order_id: str) -> NormalizedOrder:
        with sqlite3.connect(self.store.database_path, timeout=10) as db:
            row = db.execute(
                "SELECT state_json FROM broker_order_state WHERE client_order_id=?",
                (client_order_id,),
            ).fetchone()
        if row is None:
            raise BrokerEventProcessingError("order state not found")
        return self._decode_order(row[0])

    @staticmethod
    def _encode_order(order: NormalizedOrder) -> str:
        payload = asdict(order)
        payload["status"] = order.status.value
        payload["last_event_at"] = (
            order.last_event_at.isoformat() if order.last_event_at else None
        )
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _decode_order(payload: str) -> NormalizedOrder:
        data = json.loads(payload)
        data["status"] = OrderStatus(data["status"])
        data["last_event_at"] = (
            datetime.fromisoformat(data["last_event_at"])
            if data["last_event_at"] else None
        )
        return NormalizedOrder(**data)

    @staticmethod
    def _encode_event(event: BrokerOrderEvent) -> str:
        data = asdict(event)
        data["status"] = event.status.value
        data["occurred_at"] = event.occurred_at.isoformat()
        return json.dumps(data, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _aware(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise BrokerEventProcessingError("timestamp must be timezone-aware")
