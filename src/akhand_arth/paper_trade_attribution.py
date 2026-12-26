"""FIFO matched-trade attribution for the paper accounting journal."""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class MatchedPaperTrade:
    buy_fill_id: str
    sell_event_id: str
    asset: str
    quantity: int
    entry_unit_cost: float
    exit_unit_price: float
    allocated_exit_costs: float
    allocated_entry_cost_basis: float
    realized_pnl: float
    entry_at_utc: str
    exit_at_utc: str
    holding_seconds: float


@dataclass(frozen=True)
class PaperTradeAttributionReport:
    reconciled: bool
    matched_trade_count: int
    closed_quantity: int
    gross_realized_pnl: float
    total_exit_costs: float
    net_realized_pnl: float
    average_holding_seconds: float | None
    trades: tuple[MatchedPaperTrade, ...]
    errors: tuple[str, ...]


def _utc_timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid accounting timestamp: {value}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"accounting timestamp must be timezone-aware: {value}")
    return parsed.astimezone(UTC)


def build_paper_trade_attribution(
    database_path: str | Path,
    *,
    tolerance: float = 1e-7,
) -> PaperTradeAttributionReport:
    """Match every SELL quantity to FIFO BUY lots and allocate net P&L.

    Entry lot cost includes the BUY event's costs. SELL event costs are
    allocated pro-rata to the matched quantity. The source journal is read
    only; no prices, trades, or broker records are fabricated.
    """
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    with sqlite3.connect(str(database_path), timeout=10.0) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """SELECT event_id, event_type, asset, quantity, gross_amount,
            costs, realized_pnl, occurred_at_utc
            FROM paper_account_events"""
        ).fetchall()

    events: list[tuple[datetime, str, sqlite3.Row]] = []
    errors: list[str] = []
    for row in rows:
        try:
            timestamp = _utc_timestamp(row["occurred_at_utc"])
        except ValueError as exc:
            errors.append(str(exc))
            continue
        events.append((timestamp, row["event_id"], row))
    events.sort(key=lambda item: (item[0], item[1]))

    lots: dict[str, list[dict[str, object]]] = {}
    trades: list[MatchedPaperTrade] = []
    sell_realized: dict[str, float] = {}
    sell_costs: dict[str, float] = {}
    total_closed_quantity = 0

    for timestamp, event_id, event in events:
        quantity = event["quantity"]
        gross = event["gross_amount"]
        costs = event["costs"]
        if (
            isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity <= 0
            or not all(math.isfinite(value) for value in (gross, costs, event["realized_pnl"]))
            or gross <= 0
            or costs < 0
        ):
            errors.append(f"invalid accounting event values: {event_id}")
            continue
        if event["event_type"] == "BUY":
            lots.setdefault(event["asset"], []).append(
                {
                    "fill_id": event_id,
                    "remaining": quantity,
                    "unit_cost": (gross + costs) / quantity,
                    "entry_at": timestamp,
                    "entry_text": timestamp.isoformat(),
                }
            )
            continue
        if event["event_type"] != "SELL":
            errors.append(f"unknown accounting event type: {event['event_type']}")
            continue

        available = sum(
            int(lot["remaining"]) for lot in lots.get(event["asset"], [])
        )
        if quantity > available:
            errors.append(f"SELL exceeds FIFO BUY quantity: {event_id}")
            continue
        remaining = quantity
        calculated_sell_pnl = 0.0
        allocated_costs_total = 0.0
        while remaining:
            lot = next(
                item for item in lots[event["asset"]] if int(item["remaining"]) > 0
            )
            matched_quantity = min(remaining, int(lot["remaining"]))
            entry_cost = matched_quantity * float(lot["unit_cost"])
            exit_gross = gross * matched_quantity / quantity
            exit_costs = costs * matched_quantity / quantity
            realized = exit_gross - exit_costs - entry_cost
            holding_seconds = (timestamp - lot["entry_at"]).total_seconds()
            if holding_seconds < 0:
                errors.append(
                    f"SELL timestamp precedes matched BUY timestamp: {event_id}"
                )
            trades.append(
                MatchedPaperTrade(
                    buy_fill_id=str(lot["fill_id"]),
                    sell_event_id=event_id,
                    asset=event["asset"],
                    quantity=matched_quantity,
                    entry_unit_cost=float(lot["unit_cost"]),
                    exit_unit_price=gross / quantity,
                    allocated_exit_costs=exit_costs,
                    allocated_entry_cost_basis=entry_cost,
                    realized_pnl=realized,
                    entry_at_utc=str(lot["entry_text"]),
                    exit_at_utc=timestamp.isoformat(),
                    holding_seconds=holding_seconds,
                )
            )
            calculated_sell_pnl += realized
            allocated_costs_total += exit_costs
            lot["remaining"] = int(lot["remaining"]) - matched_quantity
            remaining -= matched_quantity
            total_closed_quantity += matched_quantity

        if not math.isclose(
            calculated_sell_pnl,
            event["realized_pnl"],
            rel_tol=0,
            abs_tol=tolerance,
        ):
            errors.append(
                f"matched FIFO P&L differs from SELL journal event: {event_id}"
            )
        sell_realized[event_id] = calculated_sell_pnl
        sell_costs[event_id] = allocated_costs_total

    total_pnl = sum(trade.realized_pnl for trade in trades)
    total_costs = sum(sell_costs.values())
    holding = [trade.holding_seconds for trade in trades]
    return PaperTradeAttributionReport(
        reconciled=not errors,
        matched_trade_count=len(trades),
        closed_quantity=total_closed_quantity,
        gross_realized_pnl=total_pnl + total_costs,
        total_exit_costs=total_costs,
        net_realized_pnl=total_pnl,
        average_holding_seconds=(
            sum(holding) / len(holding) if holding else None
        ),
        trades=tuple(trades),
        errors=tuple(errors),
    )
