"""Durable SQLite ledger for broker observations and idempotent reconciliation."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .broker_reconciliation import (
    BrokerOrderEvent,
    BrokerOrderRecord,
    ReconciliationResult,
    apply_broker_event,
)


class SqliteBrokerReconciliationStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._lock = threading.RLock()
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS broker_order_reconciliation (
                client_order_id TEXT PRIMARY KEY,
                record TEXT NOT NULL
            )"""
        )
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS broker_order_events (
                event_id TEXT PRIMARY KEY,
                client_order_id TEXT NOT NULL,
                received_at TEXT NOT NULL
            )"""
        )

    def register(self, record: BrokerOrderRecord) -> None:
        with self._lock:
            try:
                self._db.execute(
                    "INSERT INTO broker_order_reconciliation VALUES (?, ?)",
                    (record.client_order_id, record.model_dump_json()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("client order ID already registered") from exc

    def get(self, client_order_id: str) -> BrokerOrderRecord | None:
        with self._lock:
            row = self._db.execute(
                "SELECT record FROM broker_order_reconciliation WHERE client_order_id = ?",
                (client_order_id,),
            ).fetchone()
            return BrokerOrderRecord.model_validate_json(row[0]) if row else None

    def apply(self, client_order_id: str, event: BrokerOrderEvent) -> ReconciliationResult:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute(
                    "SELECT record FROM broker_order_reconciliation WHERE client_order_id = ?",
                    (client_order_id,),
                ).fetchone()
                if row is None:
                    raise KeyError("client order ID is not registered")
                record = BrokerOrderRecord.model_validate_json(row[0])
                duplicate = self._db.execute(
                    "SELECT client_order_id FROM broker_order_events WHERE event_id = ?",
                    (event.event_id,),
                ).fetchone()
                if duplicate:
                    if duplicate[0] != client_order_id:
                        raise ValueError(
                            "broker event ID was reused for a different client order"
                        )
                    result = ReconciliationResult(
                        accepted=True, duplicate=True, record=record
                    )
                    self._db.execute("COMMIT")
                    return result
                result = apply_broker_event(record, event)
                if result.accepted:
                    self._db.execute(
                        "UPDATE broker_order_reconciliation SET record = ? "
                        "WHERE client_order_id = ?",
                        (result.record.model_dump_json(), client_order_id),
                    )
                    self._db.execute(
                        "INSERT INTO broker_order_events VALUES (?, ?, ?)",
                        (event.event_id, client_order_id, event.event_at.isoformat()),
                    )
                self._db.execute("COMMIT")
                return result
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def close(self) -> None:
        self._db.close()
