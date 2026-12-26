"""Durable SQLite paper-order lifecycle ledger.

This ledger is local research infrastructure only. It never connects to a
broker or sends an order. SQLite transactions enforce unique approval use and
valid lifecycle transitions across process restarts.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from .paper_execution import PaperSimulatedFill


class PaperOrderStatus(StrEnum):
    OPEN = "OPEN"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


_ALLOWED_TRANSITIONS = {
    PaperOrderStatus.OPEN: {
        PaperOrderStatus.PARTIAL,
        PaperOrderStatus.FILLED,
        PaperOrderStatus.CANCELLED,
    },
    PaperOrderStatus.PARTIAL: {
        PaperOrderStatus.PARTIAL,
        PaperOrderStatus.FILLED,
        PaperOrderStatus.CANCELLED,
    },
    PaperOrderStatus.FILLED: {PaperOrderStatus.CLOSED},
    PaperOrderStatus.CLOSED: set(),
    PaperOrderStatus.CANCELLED: set(),
}


@dataclass(frozen=True)
class PaperLedgerOrder:
    order_id: str
    approval_request_id: str
    asset: str
    status: PaperOrderStatus
    quantity: int
    filled_quantity: int
    fill_payload: dict[str, object]
    created_at_utc: str
    updated_at_utc: str


class SQLitePaperLedger:
    """SQLite-backed paper ledger with atomic duplicate and state checks."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS paper_orders (
                    order_id TEXT PRIMARY KEY,
                    approval_request_id TEXT NOT NULL UNIQUE,
                    asset TEXT NOT NULL,
                    status TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    filled_quantity INTEGER NOT NULL DEFAULT 0
                        CHECK(filled_quantity >= 0 AND filled_quantity <= quantity),
                    fill_payload TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level="IMMEDIATE",
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def create_order(
        self,
        *,
        order_id: str,
        approval_request_id: str,
        asset: str,
        quantity: int,
    ) -> PaperLedgerOrder:
        """Persist a new approved paper order in OPEN state."""
        if not order_id.strip() or not approval_request_id.strip() or not asset.strip():
            raise ValueError("paper order identity cannot be blank")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("paper order quantity must be a positive integer")
        now = datetime.now(UTC).isoformat()
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO paper_orders (
                        order_id, approval_request_id, asset, status, quantity,
                        filled_quantity, fill_payload, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, 0, '{}', ?, ?)
                    """,
                    (
                        order_id,
                        approval_request_id,
                        asset,
                        PaperOrderStatus.OPEN.value,
                        quantity,
                        now,
                        now,
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM paper_orders WHERE order_id = ?", (order_id,)
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate paper order or approval request") from exc
        return self._to_order(row)

    def record_fill(self, fill: PaperSimulatedFill) -> PaperLedgerOrder:
        """Persist one completed simulated fill; approval request is unique."""
        if fill.execution_mode != "paper_only" or fill.live_order_submitted:
            raise ValueError("only non-live paper fills may enter this ledger")
        if not fill.fill_id or not fill.approval_request_id or not fill.asset.strip():
            raise ValueError("paper fill identity is incomplete")
        if fill.quantity <= 0:
            raise ValueError("paper fill quantity must be positive")
        now = datetime.now(UTC).isoformat()
        payload = json.dumps(asdict(fill), sort_keys=True, separators=(",", ":"))
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO paper_orders (
                        order_id, approval_request_id, asset, status, quantity,
                        filled_quantity, fill_payload, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fill.fill_id,
                        fill.approval_request_id,
                        fill.asset,
                        PaperOrderStatus.FILLED.value,
                        fill.quantity,
                        fill.quantity,
                        payload,
                        now,
                        now,
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM paper_orders WHERE order_id = ?",
                    (fill.fill_id,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate paper order or approval request") from exc
        return self._to_order(row)

    def transition(
        self,
        order_id: str,
        new_status: PaperOrderStatus | str,
        *,
        filled_quantity: int | None = None,
    ) -> PaperLedgerOrder:
        """Apply a valid lifecycle transition atomically.

        FILLED/CLOSED lifecycle is available for the next execution phase.
        Partial fill quantity must be explicitly supplied for PARTIAL and
        FILLED; CLOSED preserves the previously recorded filled quantity.
        """
        try:
            target = PaperOrderStatus(new_status)
        except ValueError as exc:
            raise ValueError("unknown paper order status") from exc
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM paper_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
            if row is None:
                raise ValueError("paper order not found")
            current = PaperOrderStatus(row["status"])
            if target not in _ALLOWED_TRANSITIONS[current]:
                raise ValueError(
                    f"invalid paper order transition: {current.value} -> {target.value}"
                )
            if target in {PaperOrderStatus.PARTIAL, PaperOrderStatus.FILLED}:
                if (
                    isinstance(filled_quantity, bool)
                    or not isinstance(filled_quantity, int)
                    or not 0 < filled_quantity <= row["quantity"]
                ):
                    raise ValueError("valid filled_quantity is required")
                if filled_quantity < row["filled_quantity"]:
                    raise ValueError("filled quantity cannot move backwards")
                if target is PaperOrderStatus.PARTIAL and filled_quantity >= row["quantity"]:
                    raise ValueError("PARTIAL quantity must be below total quantity")
                if target is PaperOrderStatus.FILLED and filled_quantity != row["quantity"]:
                    raise ValueError("FILLED quantity must equal total quantity")
                next_quantity = filled_quantity
            else:
                next_quantity = row["filled_quantity"]
            updated = datetime.now(UTC).isoformat()
            connection.execute(
                """
                UPDATE paper_orders
                SET status = ?, filled_quantity = ?, updated_at_utc = ?
                WHERE order_id = ? AND status = ?
                """,
                (target.value, next_quantity, updated, order_id, current.value),
            )
            refreshed = connection.execute(
                "SELECT * FROM paper_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
        return self._to_order(refreshed)

    def get(self, order_id: str) -> PaperLedgerOrder:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM paper_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
        if row is None:
            raise ValueError("paper order not found")
        return self._to_order(row)

    @staticmethod
    def _to_order(row: sqlite3.Row) -> PaperLedgerOrder:
        return PaperLedgerOrder(
            order_id=row["order_id"],
            approval_request_id=row["approval_request_id"],
            asset=row["asset"],
            status=PaperOrderStatus(row["status"]),
            quantity=row["quantity"],
            filled_quantity=row["filled_quantity"],
            fill_payload=json.loads(row["fill_payload"]),
            created_at_utc=row["created_at_utc"],
            updated_at_utc=row["updated_at_utc"],
        )
