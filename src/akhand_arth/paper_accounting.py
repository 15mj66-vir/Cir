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
from .strategy_registry import StrategyRegistry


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
class PaperTradePnLAttribution:
    event_id: str
    asset: str
    quantity: int
    gross_amount: float
    costs: float
    realized_pnl: float
    occurred_at_utc: str


@dataclass(frozen=True)
class DailyPaperReconciliation:
    utc_date: str
    event_count: int
    buy_count: int
    sell_count: int
    cash_flow: float
    realized_pnl: float
    reconciled: bool
    errors: tuple[str, ...]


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

    def __init__(
        self,
        database_path: str | Path,
        *,
        initial_cash: float,
        strategy_registry: StrategyRegistry | None = None,
    ) -> None:
        if not math.isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("initial cash must be finite and positive")
        self.database_path = str(database_path)
        self.strategy_registry = strategy_registry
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
                """CREATE TABLE IF NOT EXISTS paper_trade_strategy_metadata (
                    buy_fill_id TEXT PRIMARY KEY,
                    approval_request_id TEXT NOT NULL,
                    strategy_id TEXT NOT NULL,
                    strategy_version INTEGER NOT NULL DEFAULT 1 CHECK(strategy_version > 0),
                    strategy_family TEXT NOT NULL,
                    planned_risk_amount REAL NOT NULL CHECK(planned_risk_amount > 0),
                    setup_tag TEXT NOT NULL,
                    recorded_at_utc TEXT NOT NULL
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
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_exit_approval_claims (
                    approval_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL UNIQUE,
                    claimed_at_utc TEXT NOT NULL
                )"""
            )
            metadata_columns = {
                row["name"] for row in db.execute(
                    "PRAGMA table_info(paper_trade_strategy_metadata)"
                ).fetchall()
            }
            if "strategy_version" not in metadata_columns:
                db.execute(
                    "ALTER TABLE paper_trade_strategy_metadata "
                    "ADD COLUMN strategy_version INTEGER NOT NULL DEFAULT 1"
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

    def record_buy(
        self,
        fill: PaperSimulatedFill,
        *,
        strategy_id: str | None = None,
        strategy_family: str | None = None,
        strategy_version: int = 1,
        planned_risk_amount: float | None = None,
        setup_tag: str = "",
    ) -> None:
        """Post a paper buy and optional strategy lineage atomically."""
        metadata_values = (strategy_id, strategy_family, planned_risk_amount)
        if any(value is not None for value in metadata_values):
            if self.strategy_registry is None:
                raise ValueError(
                    "strategy registry is required for strategy-linked paper buys"
                )
            if (
                not isinstance(strategy_id, str) or not strategy_id.strip()
                or not isinstance(strategy_family, str) or not strategy_family.strip()
                or isinstance(strategy_version, bool)
                or not isinstance(strategy_version, int)
                or strategy_version <= 0
                or planned_risk_amount is None
                or not math.isfinite(planned_risk_amount)
                or planned_risk_amount <= 0
                or not isinstance(setup_tag, str)
            ):
                raise ValueError("complete valid strategy lineage metadata is required")
            try:
                registered = self.strategy_registry.get_version(
                    strategy_id, strategy_version
                )
            except ValueError as exc:
                raise ValueError(
                    "paper buy blocked: strategy version is not registered"
                ) from exc
            if registered.status != "ACTIVE":
                raise ValueError(
                    "paper buy blocked: strategy version is not ACTIVE"
                )
            if registered.family != strategy_family:
                raise ValueError(
                    "paper buy blocked: strategy family does not match registry"
                )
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
                if strategy_id is not None:
                    db.execute(
                        """INSERT INTO paper_trade_strategy_metadata
                        (buy_fill_id, approval_request_id, strategy_id,
                        strategy_version, strategy_family, planned_risk_amount,
                        setup_tag, recorded_at_utc)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            fill.fill_id,
                            fill.approval_request_id,
                            strategy_id,
                            strategy_version,
                            strategy_family,
                            planned_risk_amount,
                            setup_tag,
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
        approval_id: str | None = None,
    ) -> float:
        """Close quantity FIFO and atomically consume an optional exit approval."""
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
            if approval_id is not None:
                if not approval_id.strip():
                    raise ValueError("exit approval ID cannot be blank")
                try:
                    db.execute(
                        "INSERT INTO paper_exit_approval_claims VALUES (?, ?, ?)",
                        (approval_id, event_id, occurred_at.astimezone(UTC).isoformat()),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError("exit approval has already been consumed") from exc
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


    def strategy_metadata(self) -> tuple[dict[str, object], ...]:
        """Return immutable strategy lineage keyed to original BUY fill IDs."""
        with self._connect() as db:
            rows = db.execute(
                """SELECT buy_fill_id, approval_request_id, strategy_id,
                strategy_version, strategy_family, planned_risk_amount, setup_tag,
                recorded_at_utc
                FROM paper_trade_strategy_metadata ORDER BY recorded_at_utc, buy_fill_id"""
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def trade_pnl_attribution(self) -> tuple[PaperTradePnLAttribution, ...]:
        """Return per-sell realized P&L after FIFO cost basis and sell costs."""
        with self._connect() as db:
            rows = db.execute(
                """SELECT event_id, asset, quantity, gross_amount, costs,
                realized_pnl, occurred_at_utc FROM paper_account_events
                WHERE event_type = 'SELL'
                ORDER BY occurred_at_utc, event_id"""
            ).fetchall()
        return tuple(
            PaperTradePnLAttribution(
                event_id=row["event_id"],
                asset=row["asset"],
                quantity=row["quantity"],
                gross_amount=row["gross_amount"],
                costs=row["costs"],
                realized_pnl=row["realized_pnl"],
                occurred_at_utc=row["occurred_at_utc"],
            )
            for row in rows
        )

    def daily_reconciliation(self) -> tuple[DailyPaperReconciliation, ...]:
        """Summarize UTC-day cash flows and realized P&L after global reconciliation."""
        overall = self.reconcile()
        if not overall.reconciled:
            raise ValueError(
                "daily reconciliation blocked by accounting mismatch: "
                + "; ".join(overall.errors)
            )
        with self._connect() as db:
            rows = db.execute(
                """SELECT event_id, event_type, asset, quantity, gross_amount,
                costs, realized_pnl, occurred_at_utc
                FROM paper_account_events ORDER BY occurred_at_utc, event_id"""
            ).fetchall()
        buckets: dict[str, list[sqlite3.Row]] = {}
        for row in rows:
            day = row["occurred_at_utc"][:10]
            buckets.setdefault(day, []).append(row)
        results: list[DailyPaperReconciliation] = []
        for day, events in sorted(buckets.items()):
            cash_flow = 0.0
            realized = 0.0
            buys = 0
            sells = 0
            for event in events:
                if event["event_type"] == "BUY":
                    buys += 1
                    cash_flow -= event["gross_amount"] + event["costs"]
                elif event["event_type"] == "SELL":
                    sells += 1
                    cash_flow += event["gross_amount"] - event["costs"]
                    realized += event["realized_pnl"]
            results.append(
                DailyPaperReconciliation(
                    utc_date=day,
                    event_count=len(events),
                    buy_count=buys,
                    sell_count=sells,
                    cash_flow=cash_flow,
                    realized_pnl=realized,
                    reconciled=buys + sells == len(events),
                    errors=() if buys + sells == len(events) else (
                        "daily bucket contains an unknown event type",
                    ),
                )
            )
        return tuple(results)
