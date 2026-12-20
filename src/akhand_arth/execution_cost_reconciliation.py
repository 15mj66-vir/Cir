"""Broker execution cost and slippage reconciliation from actual fills."""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


class ExecutionCostError(ValueError):
    """Invalid actual execution or estimated cost input."""


@dataclass(frozen=True)
class ActualFill:
    quantity: int
    price: float
    side: str

    def __post_init__(self) -> None:
        if self.quantity <= 0 or self.side not in {"buy", "sell"}:
            raise ExecutionCostError("fill quantity and side are invalid")
        if not math.isfinite(self.price) or self.price <= 0:
            raise ExecutionCostError("fill price must be positive and finite")


@dataclass(frozen=True)
class ExecutionCostReport:
    requested_quantity: int
    filled_quantity: int
    remaining_quantity: int
    average_fill_price: float | None
    reference_price: float
    side: str
    gross_slippage: float
    gross_slippage_bps: float
    estimated_cost: float
    actual_cost: float
    cost_variance: float
    complete: bool


def reconcile_execution_costs(
    *,
    side: str,
    requested_quantity: int,
    reference_price: float,
    fills: tuple[ActualFill, ...],
    estimated_cost: float,
    actual_cost: float,
) -> ExecutionCostReport:
    """Compare weighted actual fills and reported costs with pre-trade estimates."""
    if side not in {"buy", "sell"} or requested_quantity <= 0:
        raise ExecutionCostError("valid side and requested quantity are required")
    if not math.isfinite(reference_price) or reference_price <= 0:
        raise ExecutionCostError("reference price must be positive and finite")
    if not math.isfinite(estimated_cost) or estimated_cost < 0:
        raise ExecutionCostError("estimated cost must be finite and non-negative")
    if not math.isfinite(actual_cost) or actual_cost < 0:
        raise ExecutionCostError("actual cost must be finite and non-negative")
    if not fills:
        raise ExecutionCostError("at least one actual fill is required")
    if any(fill.side != side for fill in fills):
        raise ExecutionCostError("fill side does not match order side")
    filled = sum(fill.quantity for fill in fills)
    if filled > requested_quantity:
        raise ExecutionCostError("actual fills exceed requested quantity")
    notional = sum(fill.quantity * fill.price for fill in fills)
    average = notional / filled
    signed_slippage = (
        average - reference_price if side == "buy" else reference_price - average
    )
    slippage_bps = signed_slippage / reference_price * 10_000
    return ExecutionCostReport(
        requested_quantity=requested_quantity,
        filled_quantity=filled,
        remaining_quantity=requested_quantity - filled,
        average_fill_price=average,
        reference_price=reference_price,
        side=side,
        gross_slippage=signed_slippage * filled,
        gross_slippage_bps=slippage_bps,
        estimated_cost=estimated_cost,
        actual_cost=actual_cost,
        cost_variance=actual_cost - estimated_cost,
        complete=filled == requested_quantity,
    )
