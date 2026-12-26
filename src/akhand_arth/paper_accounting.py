"""Durable cash, position and realized-P&L accounting for paper fills.

All prices and costs are caller-supplied simulation inputs. No market-data
feed or broker is accessed. Position cost basis uses FIFO lot accounting.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .paper_execution import PaperSimulatedFill


@dataclass(frozen=True)
class PaperAccountSnapshot:
    initial_cash: float
    cash_balance: float
    market_value: float
    realized_pnl: float
    unrealized_pnl: float
    total_equity: float
    positions: dict[str, int]
    average_cost_by_asset: dict[str, float]
    market_value_by_asset: dict[str, float]
    realized_pnl_by_asset: dict[str, float]
    unrealized_pnl_by_asset: dict[str, float]


@dataclass(frozen=True)
class PaperAccountingReconciliation:
    reconciled: bool
    expected_cash: float
    recorded_cash: float
    expected_positions: dict[str, int]
    recorded_positions: dict[str, int]
    event_count: int
    errors: tuple[str, ...]


class PaperAccountingLedger:
    """SQLite-backed paper cash and FIFO position accounting."""

    def __init__(self, database_path: str | Path, *, initial_cash: float) -> None:
        if not math.isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("initial cash must be finite and positive")
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_account (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    initial_cash REAL NOT NULL CHECK(initial_cash > 0),
                    cash_balance REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_lots (
                    lot_id TEXT PRIMARY KEY,
                    source_fill_id TEXT NOT NULL UNIQUE,
                    asset TEXT NOT NULL,
                    opened_at_utc TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    remaining_quantity INTEGER NOT NULL
                        CHECK(remaining_quantity >= 0 AND remaining_quantity <= quantity),
                    unit_cost REAL NOT NULL CHECK(unit_cost >= 0)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_account_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    asset TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    gross_amount REAL NOT NULL,
                    costs REAL NOT NULL,
                    realized_pnl REAL NOT NULL,
                    occurred_at_utc TEXT NOT NULL
                )"""
            )
            existing = db.execute(
                "SELECT initial_cash FROM paper_account WHERE singleton = 1"
            ).fetchone()
            if existing is None:
                db.execute(
                    "INSERT INTO paper_account VALUES (1, ?, ?)",
                    (initial_cash, initial_cash),
                )
            elif not math.isclose(existing["initial_cash"], initial_cash):
                raise ValueError("initial cash does not match existing paper account")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level="IMMEDIATE",
        )
        db.row_factory = sqlite3.Row
        return db

    def record_buy(self, fill: PaperSimulatedFill) -> None:
        """Post a simulated buy once; debit notional plus all estimated costs."""
        if fill.execution_mode != "paper_only" or fill.live_order_submitted:
            raise ValueError("only non-live paper fills may be accounted")
        if not fill.fill_id or not fill.approval_request_id or not fill.asset.strip():
            raise ValueError("fill identity cannot be blank")
        values = (
            fill.quantity, fill.fill_price, fill.notional, fill.total_costs,
            fill.slippage_cost, fill.brokerage, fill.other_costs,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("fill accounting values must be finite")
        if (
            isinstance(fill.quantity, bool)
            or not isinstance(fill.quantity, int)
            or fill.quantity <= 0
            or fill.fill_price <= 0
            or any(
                value < 0
                for value in (
                    fill.notional, fill.total_costs, fill.slippage_cost,
                    fill.brokerage, fill.other_costs,
                )
            )
        ):
            raise ValueError("fill accounting values are invalid")
        expected_notional = fill.quantity * fill.fill_price
        if not math.isclose(fill.notional, expected_notional, rel_tol=1e-9):
            raise ValueError("fill notional does not reconcile to quantity and price")
        if not math.isclose(
            fill.total_costs,
            fill.slippage_cost + fill.brokerage + fill.other_costs,
            rel_tol=1e-9,
        ):
            raise ValueError("fill costs do not reconcile")
        debit = fill.notional + fill.total_costs
        with self._connect() as db:
            account = db.execute(
                "SELECT cash_balance FROM paper_account WHERE singleton = 1"
            ).fetchone()
            if account["cash_balance"] + 1e-9 < debit:
                raise ValueError("insufficient paper cash for buy and costs")
            try:
                db.execute(
                    """INSERT INTO paper_lots
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        fill.fill_id,
                        fill.fill_id,
                        fill.asset,
                        fill.filled_at_utc,
                        fill.quantity,
                        fill.quantity,
                        (fill.notional + fill.total_costs) / fill.quantity,
                    ),
                )
                db.execute(
                    "UPDATE paper_account SET cash_balance = cash_balance - ? WHERE singleton = 1",
                    (debit,),
                )
                db.execute(
                    """INSERT INTO paper_account_events
                    VALUES (?, 'BUY', ?, ?, ?, ?, 0, ?)""",
                    (
                        fill.fill_id,
                        fill.asset,
                        fill.quantity,
                        fill.notional,
                        fill.total_costs,
                        fill.filled_at_utc,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate paper buy fill") from exc

    def record_sell(
        self,
        *,
        event_id: str,
        asset: str,
        quantity: int,
        price: float,
        brokerage: float,
        other_costs: float,
        occurred_at: datetime,
    ) -> float:
        """Close quantity FIFO and return realized P&L net of sell costs."""
        if not event_id.strip() or not asset.strip():
            raise ValueError("sell event identity cannot be blank")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("sell quantity must be a positive integer")
        if any(
            not math.isfinite(value) or value < 0
            for value in (price, brokerage, other_costs)
        ) or price <= 0:
            raise ValueError("sell price and costs are invalid")
        if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
            raise ValueError("sell timestamp must be timezone-aware")
        costs = brokerage + other_costs
        gross = quantity * price
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT 1 FROM paper_account_events WHERE event_id = ?", (event_id,)
            ).fetchone()
            if duplicate:
                raise ValueError("duplicate paper accounting event")
            lots = db.execute(
                """SELECT lot_id, remaining_quantity, unit_cost
                FROM paper_lots WHERE asset = ? AND remaining_quantity > 0
                ORDER BY opened_at_utc, lot_id""",
                (asset,),
            ).fetchall()
            available = sum(row["remaining_quantity"] for row in lots)
            if quantity > available:
                raise ValueError("sell quantity exceeds available paper position")
            remaining = quantity
            cost_basis = 0.0
            for lot in lots:
                if remaining == 0:
                    break
                used = min(remaining, lot["remaining_quantity"])
                cost_basis += used * lot["unit_cost"]
                db.execute(
                    """UPDATE paper_lots
                    SET remaining_quantity = remaining_quantity - ?
                    WHERE lot_id = ?""",
                    (used, lot["lot_id"]),
                )
                remaining -= used
            realized = gross - costs - cost_basis
            db.execute(
                "UPDATE paper_account SET cash_balance = cash_balance + ? WHERE singleton = 1",
                (gross - costs,),
            )
            db.execute(
                """INSERT INTO paper_account_events
                VALUES (?, 'SELL', ?, ?, ?, ?, ?, ?)""",
                (
                    event_id, asset, quantity, gross, costs, realized,
                    occurred_at.astimezone(UTC).isoformat(),
                ),
            )
        return realized

    def reconcile(self, *, tolerance: float = 1e-7) -> PaperAccountingReconciliation:
        """Recompute cash and open quantities from the immutable event journal."""
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("reconciliation tolerance must be finite and non-negative")
        with self._connect() as db:
            account = db.execute(
                "SELECT initial_cash, cash_balance FROM paper_account WHERE singleton = 1"
            ).fetchone()
            events = db.execute(
                """SELECT event_type, asset, quantity, gross_amount, costs
                FROM paper_account_events ORDER BY occurred_at_utc, event_id"""
            ).fetchall()
            lots = db.execute(
                """SELECT asset, remaining_quantity
                FROM paper_lots WHERE remaining_quantity > 0"""
            ).fetchall()
        expected_cash = account["initial_cash"]
        expected_positions: dict[str, int] = {}
        errors: list[str] = []
        for event in events:
            if event["event_type"] == "BUY":
                expected_cash -= event["gross_amount"] + event["costs"]
                expected_positions[event["asset"]] = (
                    expected_positions.get(event["asset"], 0) + event["quantity"]
                )
            elif event["event_type"] == "SELL":
                expected_cash += event["gross_amount"] - event["costs"]
                expected_positions[event["asset"]] = (
                    expected_positions.get(event["asset"], 0) - event["quantity"]
                )
            else:
                errors.append(f"unknown accounting event type: {event['event_type']}")
        expected_positions = {
            asset: quantity
            for asset, quantity in expected_positions.items()
            if quantity
        }
        recorded_positions: dict[str, int] = {}
        for lot in lots:
            recorded_positions[lot["asset"]] = (
                recorded_positions.get(lot["asset"], 0) + lot["remaining_quantity"]
            )
        recorded_cash = account["cash_balance"]
        if not math.isclose(expected_cash, recorded_cash, rel_tol=0, abs_tol=tolerance):
            errors.append("cash balance does not reconcile to event journal")
        if expected_positions != recorded_positions:
            errors.append("open position quantities do not reconcile to event journal")
        if any(quantity < 0 for quantity in expected_positions.values()):
            errors.append("event journal produces a negative position")
        return PaperAccountingReconciliation(
            reconciled=not errors,
            expected_cash=expected_cash,
            recorded_cash=recorded_cash,
            expected_positions=expected_positions,
            recorded_positions=recorded_positions,
            event_count=len(events),
            errors=tuple(errors),
        )

    def snapshot(self, *, marks: dict[str, float] | None = None) -> PaperAccountSnapshot:
        """Value open lots using explicit caller-supplied marks."""
        marks = marks or {}
        if any(
            not math.isfinite(value) or value <= 0
            for value in marks.values()
        ):
            raise ValueError("market marks must be finite and positive")
        with self._connect() as db:
            account = db.execute(
                "SELECT * FROM paper_account WHERE singleton = 1"
            ).fetchone()
            lots = db.execute(
                """SELECT asset, remaining_quantity, unit_cost
                FROM paper_lots WHERE remaining_quantity > 0
                ORDER BY asset, opened_at_utc, lot_id"""
            ).fetchall()
            events = db.execute(
                "SELECT asset, realized_pnl FROM paper_account_events"
            ).fetchall()
        quantities: dict[str, int] = {}
        cost_totals: dict[str, float] = {}
        market_value = 0.0
        cost_value = 0.0
        market_values: dict[str, float] = {}
        unrealized_values: dict[str, float] = {}
        for lot in lots:
            quantities[lot["asset"]] = (
                quantities.get(lot["asset"], 0) + lot["remaining_quantity"]
            )
            lot_cost = lot["remaining_quantity"] * lot["unit_cost"]
            cost_totals[lot["asset"]] = (
                cost_totals.get(lot["asset"], 0.0) + lot_cost
            )
            mark = marks.get(lot["asset"], lot["unit_cost"])
            lot_market_value = lot["remaining_quantity"] * mark
            market_value += lot_market_value
            cost_value += lot_cost
            market_values[lot["asset"]] = (
                market_values.get(lot["asset"], 0.0) + lot_market_value
            )
            unrealized_values[lot["asset"]] = (
                unrealized_values.get(lot["asset"], 0.0) + lot_market_value - lot_cost
            )
        realized_by_asset: dict[str, float] = {}
        for event in events:
            realized_by_asset[event["asset"]] = (
                realized_by_asset.get(event["asset"], 0.0) + event["realized_pnl"]
            )
        realized = sum(realized_by_asset.values())
        cash = account["cash_balance"]
        return PaperAccountSnapshot(
            initial_cash=account["initial_cash"],
            cash_balance=cash,
            market_value=market_value,
            realized_pnl=realized,
            unrealized_pnl=market_value - cost_value,
            total_equity=cash + market_value,
            positions=quantities,
            average_cost_by_asset={
                asset: cost_totals[asset] / quantity
                for asset, quantity in quantities.items()
            },
            market_value_by_asset=market_values,
            realized_pnl_by_asset=realized_by_asset,
            unrealized_pnl_by_asset=unrealized_values,
        )
