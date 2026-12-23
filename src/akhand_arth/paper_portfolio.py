"""Paper portfolio exposure and P&L using explicit, fresh mark inputs."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from akhand_arth.paper_orders import PaperOrder


class PortfolioValuationError(ValueError):
    "Raised when a portfolio cannot be valued safely."


@dataclass(frozen=True)
class PositionMark:
    order_id: str
    mark_price: float
    observed_at: datetime
    source: str
    currency: str
    contract_multiplier: float
    estimated_entry_cost_per_unit: float = 0.0
    estimated_exit_cost_per_unit: float = 0.0


@dataclass(frozen=True)
class PositionValuation:
    order_id: str
    instrument: str
    currency: str
    open_quantity: int
    signed_market_value: float
    gross_market_value: float
    unrealized_gross_pnl: float
    unrealized_estimated_costs: float
    unrealized_estimated_net_pnl: float
    realized_gross_pnl: float
    realized_estimated_costs: float
    realized_estimated_net_pnl: float
    mark_source: str
    mark_as_of: datetime


@dataclass(frozen=True)
class PortfolioValuation:
    as_of: datetime
    positions: tuple[PositionValuation, ...]
    totals_by_currency: dict[str, dict[str, float]]
    missing_order_ids: tuple[str, ...]
    stale_order_ids: tuple[str, ...]
    complete: bool


def value_paper_portfolio(
    orders: Iterable[PaperOrder],
    marks: Iterable[PositionMark],
    *,
    as_of: datetime,
    max_mark_age: timedelta = timedelta(seconds=15),
) -> PortfolioValuation:
    """Value positions only with explicit, fresh marks; never fill missing data with guesses."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise PortfolioValuationError("as_of must be timezone-aware")
    if max_mark_age.total_seconds() <= 0:
        raise PortfolioValuationError("max_mark_age must be positive")
    order_list = list(orders)
    mark_list = list(marks)
    if len({order.order_id for order in order_list}) != len(order_list):
        raise PortfolioValuationError("duplicate order_id in portfolio")
    if len({mark.order_id for mark in mark_list}) != len(mark_list):
        raise PortfolioValuationError("duplicate mark for order_id")
    order_map = {order.order_id: order for order in order_list}
    mark_map = {mark.order_id: mark for mark in mark_list}
    unknown_marks = set(mark_map) - set(order_map)
    if unknown_marks:
        raise PortfolioValuationError(f"marks supplied for unknown orders: {sorted(unknown_marks)}")

    missing: list[str] = []
    stale: list[str] = []
    rows: list[PositionValuation] = []
    totals: dict[str, dict[str, float]] = {}

    for order in order_list:
        if order.open_quantity <= 0 and order.exited_quantity <= 0:
            continue
        mark = mark_map.get(order.order_id)
        if mark is None:
            if order.open_quantity > 0:
                missing.append(order.order_id)
            continue
        if mark.observed_at.tzinfo is None or mark.observed_at.utcoffset() is None:
            raise PortfolioValuationError(
                f"mark timestamp must be timezone-aware: {order.order_id}"
            )
        age = as_of - mark.observed_at
        if age < timedelta(0):
            raise PortfolioValuationError(f"future mark timestamp: {order.order_id}")
        if age > max_mark_age:
            if order.open_quantity > 0:
                stale.append(order.order_id)
            continue
        numeric = (
            mark.mark_price,
            mark.contract_multiplier,
            mark.estimated_entry_cost_per_unit,
            mark.estimated_exit_cost_per_unit,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise PortfolioValuationError(f"non-finite valuation input: {order.order_id}")
        if mark.mark_price <= 0 or mark.contract_multiplier <= 0:
            raise PortfolioValuationError(
                f"mark and contract multiplier must be positive: {order.order_id}"
            )
        if min(mark.estimated_entry_cost_per_unit, mark.estimated_exit_cost_per_unit) < 0:
            raise PortfolioValuationError(f"estimated costs cannot be negative: {order.order_id}")
        if not mark.source.strip() or not mark.currency.strip():
            raise PortfolioValuationError(
                f"mark source and currency are required: {order.order_id}"
            )
        if order.average_entry_price is None and (order.open_quantity or order.exited_quantity):
            raise PortfolioValuationError(f"entry price missing: {order.order_id}")

        direction = 1.0 if order.side == "buy" else -1.0
        open_qty = order.open_quantity
        signed_value = direction * mark.mark_price * open_qty * mark.contract_multiplier
        gross_value = abs(signed_value)
        unrealized_gross = (
            (mark.mark_price - order.average_entry_price)
            * direction
            * open_qty
            * mark.contract_multiplier
        )
        unrealized_costs = (
            mark.estimated_entry_cost_per_unit + mark.estimated_exit_cost_per_unit
        ) * open_qty
        realized_gross = 0.0
        if order.exited_quantity:
            if order.average_exit_price is None:
                raise PortfolioValuationError(f"exit price missing: {order.order_id}")
            realized_gross = (
                (order.average_exit_price - order.average_entry_price)
                * direction
                * order.exited_quantity
                * mark.contract_multiplier
            )
        realized_costs = (
            mark.estimated_entry_cost_per_unit + mark.estimated_exit_cost_per_unit
        ) * order.exited_quantity
        row = PositionValuation(
            order_id=order.order_id,
            instrument=order.instrument,
            currency=mark.currency,
            open_quantity=open_qty,
            signed_market_value=signed_value,
            gross_market_value=gross_value,
            unrealized_gross_pnl=unrealized_gross,
            unrealized_estimated_costs=unrealized_costs,
            unrealized_estimated_net_pnl=unrealized_gross - unrealized_costs,
            realized_gross_pnl=realized_gross,
            realized_estimated_costs=realized_costs,
            realized_estimated_net_pnl=realized_gross - realized_costs,
            mark_source=mark.source,
            mark_as_of=mark.observed_at,
        )
        rows.append(row)
        bucket = totals.setdefault(
            mark.currency,
            {
                "signed_market_value": 0.0,
                "gross_market_value": 0.0,
                "unrealized_gross_pnl": 0.0,
                "unrealized_estimated_costs": 0.0,
                "unrealized_estimated_net_pnl": 0.0,
                "realized_gross_pnl": 0.0,
                "realized_estimated_costs": 0.0,
                "realized_estimated_net_pnl": 0.0,
            },
        )
        for field_name in bucket:
            bucket[field_name] += getattr(row, field_name)

    return PortfolioValuation(
        as_of=as_of,
        positions=tuple(rows),
        totals_by_currency=totals,
        missing_order_ids=tuple(sorted(missing)),
        stale_order_ids=tuple(sorted(stale)),
        complete=not missing and not stale,
    )
