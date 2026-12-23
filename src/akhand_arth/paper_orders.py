"""Paper-only order lifecycle with optional durable SQLite event ledger."""

from __future__ import annotations

import copy
import json
import sqlite3
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from threading import RLock
from uuid import uuid4


class OrderLifecycleError(RuntimeError):
    "Raised when a paper order transition is invalid."


class PaperOrderStatus(StrEnum):
    PENDING = "pending"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    STOPPED = "stopped"
    TARGET_HIT = "target_hit"


@dataclass(frozen=True)
class PaperOrderEvent:
    event_id: str
    order_id: str
    event_type: str
    timestamp: datetime
    quantity: int
    price: float | None = None
    reason: str | None = None


@dataclass
class PaperOrder:
    order_id: str
    proposal_id: str
    instrument: str
    side: str
    quantity: int
    stop_price: float
    target_price: float | None
    status: PaperOrderStatus = PaperOrderStatus.PENDING
    filled_quantity: int = 0
    exited_quantity: int = 0
    average_entry_price: float | None = None
    average_exit_price: float | None = None
    version: int = 0
    events: list[PaperOrderEvent] = field(default_factory=list)

    @property
    def open_quantity(self) -> int:
        return self.filled_quantity - self.exited_quantity


class SQLitePaperOrderLedger:
    """Single-node durable order/event store. SQLite is not a distributed broker."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise OrderLifecycleError("use a file-backed SQLite database for durable order state")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS paper_orders (
                    order_id TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL UNIQUE,
                    snapshot_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(paper_orders)")}
            if "version" not in columns:
                connection.execute(
                    "ALTER TABLE paper_orders ADD COLUMN version INTEGER NOT NULL DEFAULT 1"
                )
            connection.execute("""
                CREATE TABLE IF NOT EXISTS paper_order_events (
                    event_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    FOREIGN KEY(order_id) REFERENCES paper_orders(order_id)
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @staticmethod
    def _order_payload(order: PaperOrder) -> dict:
        return {
            "order_id": order.order_id,
            "proposal_id": order.proposal_id,
            "instrument": order.instrument,
            "side": order.side,
            "quantity": order.quantity,
            "stop_price": order.stop_price,
            "target_price": order.target_price,
            "status": order.status.value,
            "filled_quantity": order.filled_quantity,
            "exited_quantity": order.exited_quantity,
            "average_entry_price": order.average_entry_price,
            "average_exit_price": order.average_exit_price,
            "version": order.version,
        }

    @staticmethod
    def _event_payload(event: PaperOrderEvent) -> dict:
        payload = asdict(event)
        payload["timestamp"] = event.timestamp.isoformat()
        return payload

    def persist(self, order: PaperOrder, event: PaperOrderEvent) -> int:
        """Compare-and-swap snapshot and append event in one SQLite transaction."""
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT version FROM paper_orders WHERE order_id=?",
                    (order.order_id,),
                ).fetchone()
                if row is None:
                    if order.version != 0:
                        raise OrderLifecycleError("stale order version; reload before retrying")
                    next_version = 1
                    snapshot_order = copy.deepcopy(order)
                    snapshot_order.version = next_version
                    connection.execute(
                        "INSERT INTO paper_orders("
                        "order_id,proposal_id,snapshot_json,updated_at,version"
                        ") VALUES (?,?,?,?,?)",
                        (
                            order.order_id,
                            order.proposal_id,
                            json.dumps(self._order_payload(snapshot_order), sort_keys=True),
                            event.timestamp.isoformat(),
                            next_version,
                        ),
                    )
                else:
                    stored_version = row["version"]
                    if stored_version != order.version:
                        raise OrderLifecycleError(
                            f"stale order version: expected {order.version}, found {stored_version}"
                        )
                    next_version = stored_version + 1
                    snapshot_order = copy.deepcopy(order)
                    snapshot_order.version = next_version
                    cursor = connection.execute(
                        "UPDATE paper_orders SET snapshot_json=?,updated_at=?,version=? "
                        "WHERE order_id=? AND version=?",
                        (
                            json.dumps(self._order_payload(snapshot_order), sort_keys=True),
                            event.timestamp.isoformat(),
                            next_version,
                            order.order_id,
                            stored_version,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise OrderLifecycleError("concurrent order update; reload before retrying")
                connection.execute(
                    "INSERT INTO paper_order_events(event_id,order_id,event_json) VALUES (?,?,?)",
                    (
                        event.event_id,
                        order.order_id,
                        json.dumps(self._event_payload(event), sort_keys=True),
                    ),
                )
                return next_version
        except sqlite3.IntegrityError as exc:
            raise OrderLifecycleError(
                "duplicate proposal or event in durable paper ledger"
            ) from exc

    def integrity_check(self) -> dict:
        """Check snapshot/event correspondence without attempting silent repair."""
        issues: list[str] = []
        with self._connect() as connection:
            order_rows = connection.execute(
                "SELECT order_id,snapshot_json,updated_at,version FROM paper_orders"
            ).fetchall()
            event_rows = connection.execute(
                "SELECT event_id,order_id,event_json FROM paper_order_events ORDER BY rowid"
            ).fetchall()
        events_by_order: dict[str, list[dict]] = {}
        seen_ids: set[str] = set()
        for row in event_rows:
            if row["event_id"] in seen_ids:
                issues.append("duplicate event id: " + row["event_id"])
            seen_ids.add(row["event_id"])
            try:
                event = json.loads(row["event_json"])
                if (
                    event.get("event_id") != row["event_id"]
                    or event.get("order_id") != row["order_id"]
                ):
                    issues.append("event index mismatch: " + row["event_id"])
                events_by_order.setdefault(row["order_id"], []).append(event)
            except (TypeError, ValueError, json.JSONDecodeError):
                issues.append("invalid event JSON: " + row["event_id"])
        for row in order_rows:
            order_id = row["order_id"]
            try:
                snapshot = json.loads(row["snapshot_json"])
            except (TypeError, ValueError, json.JSONDecodeError):
                issues.append("invalid snapshot JSON: " + order_id)
                continue
            events = events_by_order.get(order_id, [])
            if not events or events[0].get("event_type") != "placed":
                issues.append("missing initial placed event: " + order_id)
            if len(events) != row["version"]:
                issues.append(
                    f"event/version mismatch: {order_id} "
                    f"snapshot={row['version']} events={len(events)}"
                )
            if snapshot.get("version") != row["version"]:
                issues.append("snapshot/database version mismatch: " + order_id)
        orphan_ids = set(events_by_order) - {row["order_id"] for row in order_rows}
        for order_id in sorted(orphan_ids):
            issues.append("orphan event history: " + order_id)
        return {
            "ok": not issues,
            "order_count": len(order_rows),
            "event_count": len(event_rows),
            "issues": tuple(issues),
        }

    def load_orders(self) -> list[PaperOrder]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT order_id, snapshot_json FROM paper_orders ORDER BY updated_at, order_id"
            ).fetchall()
            event_rows = connection.execute(
                "SELECT event_json FROM paper_order_events ORDER BY rowid"
            ).fetchall()
        events_by_order: dict[str, list[PaperOrderEvent]] = {}
        for row in event_rows:
            payload = json.loads(row["event_json"])
            payload["timestamp"] = datetime.fromisoformat(payload["timestamp"])
            event = PaperOrderEvent(**payload)
            events_by_order.setdefault(event.order_id, []).append(event)
        orders = []
        for row in rows:
            payload = json.loads(row["snapshot_json"])
            payload.setdefault("version", row["version"] if "version" in row.keys() else 1)
            payload["status"] = PaperOrderStatus(payload["status"])
            orders.append(PaperOrder(**payload, events=events_by_order.get(row["order_id"], [])))
        return orders


class PaperOrderLifecycle:
    """Deterministic paper-only state machine; no broker or exchange calls."""

    def __init__(self, ledger: SQLitePaperOrderLedger | None = None) -> None:
        self.ledger = ledger
        self.orders: dict[str, PaperOrder] = {}
        self._lock = RLock()
        if ledger is not None:
            self.orders = {order.order_id: order for order in ledger.load_orders()}

    @staticmethod
    def _timestamp(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise OrderLifecycleError("timezone-aware timestamp required")

    def _event(
        self,
        order: PaperOrder,
        event_type: str,
        at: datetime,
        quantity: int,
        price: float | None = None,
        reason: str | None = None,
    ) -> PaperOrderEvent:
        event = PaperOrderEvent(
            event_id=str(uuid4()),
            order_id=order.order_id,
            event_type=event_type,
            timestamp=at,
            quantity=quantity,
            price=price,
            reason=reason,
        )
        if self.ledger is not None:
            order.version = self.ledger.persist(order, event)
        order.events.append(event)
        return event

    @staticmethod
    def _commit_candidate(current: PaperOrder, candidate: PaperOrder) -> PaperOrder:
        """Publish a persisted candidate while preserving caller-held object identity."""
        for item in fields(PaperOrder):
            if item.name != "events":
                setattr(current, item.name, getattr(candidate, item.name))
        current.events = candidate.events
        return current

    def place(
        self,
        *,
        proposal_id: str,
        instrument: str,
        side: str,
        quantity: int,
        stop_price: float,
        target_price: float | None,
        at: datetime,
    ) -> PaperOrder:
        with self._lock:
            self._timestamp(at)
            if not proposal_id or not instrument:
                raise OrderLifecycleError("proposal_id and instrument are required")
            if any(o.proposal_id == proposal_id for o in self.orders.values()):
                raise OrderLifecycleError("proposal_id has already been used for a paper order")
            if side not in {"buy", "sell"}:
                raise OrderLifecycleError("side must be buy or sell")
            if quantity <= 0 or stop_price <= 0:
                raise OrderLifecycleError("quantity and stop_price must be positive")
            if target_price is not None and target_price <= 0:
                raise OrderLifecycleError("target_price must be positive")
            if target_price is not None:
                invalid_target = (
                    target_price <= stop_price if side == "buy" else target_price >= stop_price
                )
                if invalid_target:
                    raise OrderLifecycleError("target must be beyond stop in profit direction")
            order = PaperOrder(
                order_id=str(uuid4()),
                proposal_id=proposal_id,
                instrument=instrument,
                side=side,
                quantity=quantity,
                stop_price=stop_price,
                target_price=target_price,
            )
            self._event(order, "placed", at, quantity, reason="paper simulation only")
            self.orders[order.order_id] = order
            return order

    def fill(self, order_id: str, *, quantity: int, price: float, at: datetime) -> PaperOrder:
        with self._lock:
            self._timestamp(at)
            order = self._get(order_id)
            if order.status not in {PaperOrderStatus.PENDING, PaperOrderStatus.PARTIALLY_FILLED}:
                raise OrderLifecycleError("order cannot be filled in its current state")
            if quantity <= 0 or order.filled_quantity + quantity > order.quantity:
                raise OrderLifecycleError("fill quantity exceeds remaining order quantity")
            if price <= 0:
                raise OrderLifecycleError("fill price must be positive")
            candidate = copy.deepcopy(order)
            old_value = (candidate.average_entry_price or 0.0) * candidate.filled_quantity
            new_filled_quantity = candidate.filled_quantity + quantity
            new_average = (old_value + price * quantity) / new_filled_quantity
            if candidate.side == "buy":
                invalid_bracket = price <= candidate.stop_price or (
                    candidate.target_price is not None and price >= candidate.target_price
                )
            else:
                invalid_bracket = price >= candidate.stop_price or (
                    candidate.target_price is not None and price <= candidate.target_price
                )
            if invalid_bracket:
                raise OrderLifecycleError(
                    "fill price is outside the protective stop/target bracket"
                )
            candidate.filled_quantity = new_filled_quantity
            candidate.average_entry_price = new_average
            candidate.status = (
                PaperOrderStatus.FILLED
                if candidate.filled_quantity == candidate.quantity
                else PaperOrderStatus.PARTIALLY_FILLED
            )
            self._event(candidate, "fill", at, quantity, price)
            return self._commit_candidate(order, candidate)

    def cancel(self, order_id: str, *, at: datetime, reason: str = "operator_cancel") -> PaperOrder:
        with self._lock:
            self._timestamp(at)
            order = self._get(order_id)
            if order.status not in {PaperOrderStatus.PENDING, PaperOrderStatus.PARTIALLY_FILLED}:
                raise OrderLifecycleError(
                    "only pending or partially filled orders can be cancelled"
                )
            candidate = copy.deepcopy(order)
            candidate.status = PaperOrderStatus.CANCELLED
            self._event(
                candidate,
                "cancelled",
                at,
                candidate.quantity - candidate.filled_quantity,
                reason=reason,
            )
            return self._commit_candidate(order, candidate)

    def reject(self, order_id: str, *, at: datetime, reason: str) -> PaperOrder:
        with self._lock:
            self._timestamp(at)
            order = self._get(order_id)
            if order.status is not PaperOrderStatus.PENDING:
                raise OrderLifecycleError("only pending orders can be rejected")
            if not reason:
                raise OrderLifecycleError("rejection reason is required")
            candidate = copy.deepcopy(order)
            candidate.status = PaperOrderStatus.REJECTED
            self._event(candidate, "rejected", at, candidate.quantity, reason=reason)
            return self._commit_candidate(order, candidate)

    def mark_price(self, order_id: str, *, price: float, at: datetime) -> PaperOrder:
        with self._lock:
            self._timestamp(at)
            order = self._get(order_id)
            if price <= 0:
                raise OrderLifecycleError("mark price must be positive")
            if order.open_quantity <= 0 or order.status not in {
                PaperOrderStatus.FILLED,
                PaperOrderStatus.PARTIALLY_FILLED,
                PaperOrderStatus.CANCELLED,
            }:
                return order
            stop_hit = (
                price <= order.stop_price if order.side == "buy" else price >= order.stop_price
            )
            target_hit = order.target_price is not None and (
                price >= order.target_price if order.side == "buy" else price <= order.target_price
            )
            if not stop_hit and not target_hit:
                return order
            candidate = copy.deepcopy(order)
            quantity = candidate.open_quantity
            candidate.exited_quantity += quantity
            candidate.average_exit_price = price
            candidate.status = PaperOrderStatus.STOPPED if stop_hit else PaperOrderStatus.TARGET_HIT
            self._event(
                candidate,
                "stop_triggered" if stop_hit else "target_triggered",
                at,
                quantity,
                price,
            )
            return self._commit_candidate(order, candidate)

    def open_positions(self) -> list[PaperOrder]:
        """Return all orders with filled quantity still open."""
        with self._lock:
            return [order for order in self.orders.values() if order.open_quantity > 0]

    def _get(self, order_id: str) -> PaperOrder:
        try:
            return self.orders[order_id]
        except KeyError as exc:
            raise OrderLifecycleError("unknown paper order") from exc
