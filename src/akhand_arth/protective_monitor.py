"""Protective monitoring for open paper positions using validated fresh marks."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from akhand_arth.paper_orders import PaperOrderLifecycle, PaperOrderStatus


class ProtectiveMonitorError(ValueError):
    "Raised when protective monitoring inputs are invalid."


@dataclass(frozen=True)
class ProtectiveMark:
    order_id: str
    price: float
    observed_at: datetime
    received_at: datetime
    source: str


@dataclass(frozen=True)
class ProtectiveAction:
    order_id: str
    action: str
    reason: str
    mark_price: float | None
    observed_at: datetime
    checked_at: datetime
    simulated: bool = True
    event_id: str | None = None


@dataclass(frozen=True)
class ProtectiveMonitorReport:
    checked_at: datetime
    actions: tuple[ProtectiveAction, ...]
    missing_order_ids: tuple[str, ...]
    stale_order_ids: tuple[str, ...]
    complete: bool


class SQLiteProtectiveAudit:
    """Append-only local audit for protective checks and simulated exits."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ProtectiveMonitorError("file-backed audit database required")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS protective_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key TEXT UNIQUE,
                order_id TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL,
                mark_price REAL, observed_at TEXT NOT NULL, checked_at TEXT NOT NULL
            )""")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(protective_events)")}
            if "idempotency_key" not in columns:
                connection.execute("ALTER TABLE protective_events ADD COLUMN idempotency_key TEXT")
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_protective_event_key "
                    "ON protective_events(idempotency_key)"
                )

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    def record(self, action: ProtectiveAction) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO protective_events
                (idempotency_key, order_id, action, reason, mark_price, observed_at, checked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    action.event_id,
                    action.order_id,
                    action.action,
                    action.reason,
                    action.mark_price,
                    action.observed_at.isoformat(),
                    action.checked_at.isoformat(),
                ),
            )
            return cursor.rowcount == 1

    def list_events(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT order_id, action, reason, mark_price, observed_at, "
                "checked_at, idempotency_key FROM protective_events ORDER BY event_id"
            ).fetchall()
        return [dict(row) for row in rows]


class PaperProtectiveMonitor:
    """Checks every open position; stale/missing marks alert but never fabricate an exit."""

    def __init__(
        self,
        *,
        lifecycle: PaperOrderLifecycle,
        audit: SQLiteProtectiveAudit,
        max_mark_age: timedelta = timedelta(seconds=5),
        max_receive_lag: timedelta = timedelta(seconds=2),
    ):
        if max_mark_age.total_seconds() <= 0 or max_receive_lag.total_seconds() < 0:
            raise ProtectiveMonitorError("invalid mark freshness limits")
        self.lifecycle = lifecycle
        self.audit = audit
        self.max_mark_age = max_mark_age
        self.max_receive_lag = max_receive_lag

    def check(
        self,
        marks: list[ProtectiveMark],
        *,
        checked_at: datetime,
    ) -> ProtectiveMonitorReport:
        if checked_at.tzinfo is None or checked_at.utcoffset() is None:
            raise ProtectiveMonitorError("checked_at must be timezone-aware")
        if len({mark.order_id for mark in marks}) != len(marks):
            raise ProtectiveMonitorError("duplicate protective mark")
        open_orders = self.lifecycle.open_positions()
        order_map = {order.order_id: order for order in open_orders}
        mark_map = {mark.order_id: mark for mark in marks}
        unknown = set(mark_map) - set(order_map)
        if unknown:
            raise ProtectiveMonitorError(f"marks supplied for non-open orders: {sorted(unknown)}")
        actions: list[ProtectiveAction] = []
        missing: list[str] = []
        stale: list[str] = []
        for order in open_orders:
            mark = mark_map.get(order.order_id)
            if mark is None:
                missing.append(order.order_id)
                action = ProtectiveAction(
                    order.order_id,
                    "ALERT",
                    "missing mark; position remains open",
                    None,
                    checked_at,
                    checked_at,
                    event_id=str(
                        uuid5(
                            NAMESPACE_URL,
                            f"{order.order_id}|ALERT_MISSING|{checked_at.isoformat()}",
                        )
                    ),
                )
                actions.append(action)
                self.audit.record(action)
                continue
            for name, timestamp in (
                ("observed_at", mark.observed_at),
                ("received_at", mark.received_at),
            ):
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    raise ProtectiveMonitorError(f"{name} must be timezone-aware")
            if not mark.source.strip():
                raise ProtectiveMonitorError("mark source is required")
            if not math.isfinite(mark.price) or mark.price <= 0:
                raise ProtectiveMonitorError("mark price must be positive and finite")
            age = checked_at - mark.observed_at
            receive_lag = mark.received_at - mark.observed_at
            if age < timedelta(0) or receive_lag < timedelta(0):
                raise ProtectiveMonitorError(
                    "protective mark timestamp is future-dated or unordered"
                )
            if age > self.max_mark_age or receive_lag > self.max_receive_lag:
                stale.append(order.order_id)
                action = ProtectiveAction(
                    order.order_id,
                    "ALERT",
                    "stale mark; no simulated exit applied",
                    mark.price,
                    mark.observed_at,
                    checked_at,
                    event_id=str(
                        uuid5(
                            NAMESPACE_URL,
                            f"{order.order_id}|ALERT_STALE|"
                            f"{mark.observed_at.isoformat()}|{checked_at.isoformat()}",
                        )
                    ),
                )
                actions.append(action)
                self.audit.record(action)
                continue
            before = order.status
            self.lifecycle.mark_price(
                order.order_id,
                price=mark.price,
                at=checked_at,
            )
            if order.status is not before:
                action = ProtectiveAction(
                    order.order_id,
                    "SIMULATED_EXIT",
                    (
                        "stop priority"
                        if order.status is PaperOrderStatus.STOPPED
                        else "target reached"
                    ),
                    mark.price,
                    mark.observed_at,
                    checked_at,
                    event_id=str(
                        uuid5(
                            NAMESPACE_URL,
                            f"{order.order_id}|SIMULATED_EXIT|{checked_at.isoformat()}",
                        )
                    ),
                )
            else:
                action = ProtectiveAction(
                    order.order_id,
                    "MONITORED",
                    "fresh mark; protective levels not crossed",
                    mark.price,
                    mark.observed_at,
                    checked_at,
                    event_id=str(
                        uuid5(
                            NAMESPACE_URL,
                            f"{order.order_id}|MONITORED|{mark.source}|"
                            f"{mark.observed_at.isoformat()}|{checked_at.isoformat()}",
                        )
                    ),
                )
            actions.append(action)
            self.audit.record(action)
        return ProtectiveMonitorReport(
            checked_at,
            tuple(actions),
            tuple(sorted(missing)),
            tuple(sorted(stale)),
            not missing and not stale,
        )
