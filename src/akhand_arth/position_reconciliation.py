"""Independent FIFO position and trade-level reconciliation for paper accounting.

This module reads the paper accounting journal and lot table only. It does not
mutate accounting, infer market prices, or access a broker.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PaperLotReconciliation:
    lot_id: str
    source_fill_id: str
    asset: str
    acquired_quantity: int
    expected_remaining_quantity: int
    recorded_remaining_quantity: int
    unit_cost: float
    realized_pnl_allocated: float
    reconciled: bool


@dataclass(frozen=True)
class PaperPositionReconciliation:
    asset: str
    bought_quantity: int
    sold_quantity: int
    expected_open_quantity: int
    recorded_open_quantity: int
    expected_realized_pnl: float
    recorded_realized_pnl: float
    reconciled: bool
    errors: tuple[str, ...]


@dataclass(frozen=True)
class PaperPositionReconciliationReport:
    reconciled: bool
    event_count: int
    lot_count: int
    positions: tuple[PaperPositionReconciliation, ...]
    lots: tuple[PaperLotReconciliation, ...]
    errors: tuple[str, ...]


def reconcile_paper_positions(
    database_path: str | Path,
    *,
    tolerance: float = 1e-7,
) -> PaperPositionReconciliationReport:
    """Rebuild FIFO position state from events and compare persisted lots.

    BUY events create FIFO lots. SELL events consume the oldest available lots.
    Sell costs are included once at event level, and expected realized P&L is
    independently recalculated from FIFO cost basis. Persisted lot quantities
    and event-level realized P&L are then checked against that reconstruction.
    """
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    with sqlite3.connect(str(database_path), timeout=10.0) as db:
        db.row_factory = sqlite3.Row
        events = db.execute(
            """SELECT event_id, event_type, asset, quantity, gross_amount,
            costs, realized_pnl, occurred_at_utc
            FROM paper_account_events
            ORDER BY occurred_at_utc, event_id"""
        ).fetchall()
        persisted_lots = db.execute(
            """SELECT lot_id, source_fill_id, asset, quantity,
            remaining_quantity, unit_cost, opened_at_utc
            FROM paper_lots ORDER BY opened_at_utc, lot_id"""
        ).fetchall()

    fifo: dict[str, list[dict[str, object]]] = {}
    bought: dict[str, int] = {}
    sold: dict[str, int] = {}
    expected_realized: dict[str, float] = {}
    recorded_realized: dict[str, float] = {}
    errors: list[str] = []
    event_ids: set[str] = set()

    for event in events:
        event_id = event["event_id"]
        event_type = event["event_type"]
        asset = event["asset"]
        quantity = event["quantity"]
        if event_id in event_ids:
            errors.append(f"duplicate event identity: {event_id}")
        event_ids.add(event_id)
        if (
            not isinstance(quantity, int)
            or quantity <= 0
            or not math.isfinite(event["gross_amount"])
            or not math.isfinite(event["costs"])
            or not math.isfinite(event["realized_pnl"])
        ):
            errors.append(f"invalid accounting event values: {event_id}")
            continue
        if event_type == "BUY":
            if event["gross_amount"] <= 0 or event["costs"] < 0:
                errors.append(f"invalid BUY amount or costs: {event_id}")
                continue
            unit_cost = (event["gross_amount"] + event["costs"]) / quantity
            fifo.setdefault(asset, []).append(
                {
                    "event_id": event_id,
                    "remaining": quantity,
                    "unit_cost": unit_cost,
                    "realized": 0.0,
                }
            )
            bought[asset] = bought.get(asset, 0) + quantity
        elif event_type == "SELL":
            if event["gross_amount"] <= 0 or event["costs"] < 0:
                errors.append(f"invalid SELL amount or costs: {event_id}")
                continue
            available = sum(
                int(lot["remaining"]) for lot in fifo.get(asset, [])
            )
            if quantity > available:
                errors.append(f"SELL exceeds reconstructed FIFO lots: {event_id}")
                continue
            remaining = quantity
            cost_basis = 0.0
            while remaining:
                lot = next(
                    item for item in fifo[asset] if int(item["remaining"]) > 0
                )
                used = min(remaining, int(lot["remaining"]))
                allocated_basis = used * float(lot["unit_cost"])
                cost_basis += allocated_basis
                lot["remaining"] = int(lot["remaining"]) - used
                lot["realized"] = float(lot["realized"]) + (
                    event["gross_amount"] * used / quantity
                    - event["costs"] * used / quantity
                    - allocated_basis
                )
                remaining -= used
            pnl = event["gross_amount"] - event["costs"] - cost_basis
            expected_realized[asset] = expected_realized.get(asset, 0.0) + pnl
            recorded_realized[asset] = (
                recorded_realized.get(asset, 0.0) + event["realized_pnl"]
            )
            sold[asset] = sold.get(asset, 0) + quantity
        else:
            errors.append(f"unknown accounting event type: {event_type}")

    persisted_by_fill = {row["source_fill_id"]: row for row in persisted_lots}
    expected_fill_ids = {
        str(lot["event_id"])
        for asset_lots in fifo.values()
        for lot in asset_lots
    }
    for fill_id in sorted(expected_fill_ids - set(persisted_by_fill)):
        errors.append(f"BUY event has no persisted FIFO lot: {fill_id}")
    for fill_id in sorted(set(persisted_by_fill) - expected_fill_ids):
        errors.append(f"orphan persisted FIFO lot: {fill_id}")

    lot_reports: list[PaperLotReconciliation] = []
    recorded_open: dict[str, int] = {}
    expected_open: dict[str, int] = {}
    for asset, asset_lots in fifo.items():
        for lot in asset_lots:
            fill_id = str(lot["event_id"])
            persisted = persisted_by_fill.get(fill_id)
            expected_remaining = int(lot["remaining"])
            recorded_remaining = (
                int(persisted["remaining_quantity"]) if persisted else -1
            )
            expected_open[asset] = expected_open.get(asset, 0) + expected_remaining
            if persisted:
                recorded_open[asset] = (
                    recorded_open.get(asset, 0) + recorded_remaining
                )
            lot_errors: list[str] = []
            if persisted is None:
                lot_errors.append("missing persisted lot")
            else:
                if persisted["asset"] != asset:
                    lot_errors.append("persisted lot asset differs from BUY event")
                if persisted["quantity"] != (
                    expected_remaining
                    + sum(
                        0 for _ in ()
                    )
                ):
                    # Original quantity is validated below against the BUY event.
                    buy_event = next(
                        event for event in events if event["event_id"] == fill_id
                    )
                    if persisted["quantity"] != buy_event["quantity"]:
                        lot_errors.append("persisted lot original quantity mismatch")
                if not math.isclose(
                    float(persisted["unit_cost"]),
                    float(lot["unit_cost"]),
                    rel_tol=0,
                    abs_tol=tolerance,
                ):
                    lot_errors.append("persisted FIFO unit cost mismatch")
                if recorded_remaining != expected_remaining:
                    lot_errors.append("persisted remaining quantity mismatch")
            lot_reports.append(
                PaperLotReconciliation(
                    lot_id=(persisted["lot_id"] if persisted else ""),
                    source_fill_id=fill_id,
                    asset=asset,
                    acquired_quantity=(
                        int(persisted["quantity"]) if persisted else 0
                    ),
                    expected_remaining_quantity=expected_remaining,
                    recorded_remaining_quantity=recorded_remaining,
                    unit_cost=float(lot["unit_cost"]),
                    realized_pnl_allocated=float(lot["realized"]),
                    reconciled=not lot_errors,
                )
            )
            errors.extend(f"{fill_id}: {item}" for item in lot_errors)

    position_reports: list[PaperPositionReconciliation] = []
    all_assets = sorted(set(bought) | set(sold) | set(recorded_open))
    for asset in all_assets:
        position_errors: list[str] = []
        expected_quantity = bought.get(asset, 0) - sold.get(asset, 0)
        recorded_quantity = recorded_open.get(asset, 0)
        if expected_quantity != expected_open.get(asset, 0):
            position_errors.append("reconstructed FIFO open quantity mismatch")
        if expected_quantity != recorded_quantity:
            position_errors.append("persisted open quantity mismatch")
        if not math.isclose(
            expected_realized.get(asset, 0.0),
            recorded_realized.get(asset, 0.0),
            rel_tol=0,
            abs_tol=tolerance,
        ):
            position_errors.append("realized P&L differs from independent FIFO calculation")
        position_reports.append(
            PaperPositionReconciliation(
                asset=asset,
                bought_quantity=bought.get(asset, 0),
                sold_quantity=sold.get(asset, 0),
                expected_open_quantity=expected_quantity,
                recorded_open_quantity=recorded_quantity,
                expected_realized_pnl=expected_realized.get(asset, 0.0),
                recorded_realized_pnl=recorded_realized.get(asset, 0.0),
                reconciled=not position_errors,
                errors=tuple(position_errors),
            )
        )
        errors.extend(f"{asset}: {item}" for item in position_errors)

    return PaperPositionReconciliationReport(
        reconciled=not errors,
        event_count=len(events),
        lot_count=len(persisted_lots),
        positions=tuple(position_reports),
        lots=tuple(lot_reports),
        errors=tuple(errors),
    )
