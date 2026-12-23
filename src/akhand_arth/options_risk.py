"""Conservative sizing primitives for options strategies.

Inputs must be supplied by validated market/broker adapters. This module does
not estimate margin or guarantee realized loss limits under gaps, slippage,
assignment or liquidity failure.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskBudget:
    capital: float
    risk_fraction: float = 0.005

    def __post_init__(self) -> None:
        if not math.isfinite(self.capital) or self.capital <= 0:
            raise ValueError("capital must be positive and finite")
        if not math.isfinite(self.risk_fraction) or not 0 < self.risk_fraction <= 0.005:
            raise ValueError("risk_fraction must be greater than zero and at most 0.5%")

    @property
    def amount(self) -> float:
        return self.capital * self.risk_fraction


@dataclass(frozen=True)
class SizingResult:
    contracts: int
    planned_risk_per_contract: float
    total_planned_risk: float
    unused_budget: float


def size_defined_risk_position(
    budget: RiskBudget,
    max_loss_per_contract: float,
    estimated_cost_per_contract: float = 0.0,
    safety_buffer_fraction: float = 0.10,
) -> SizingResult:
    """Size a defined-risk position using max loss plus estimated costs.

    A safety buffer is withheld from the budget. This is a planning estimate,
    not a guarantee against gap, assignment or execution losses.
    """
    if not math.isfinite(max_loss_per_contract) or max_loss_per_contract <= 0:
        raise ValueError("max_loss_per_contract must be positive and finite")
    if not math.isfinite(estimated_cost_per_contract) or estimated_cost_per_contract < 0:
        raise ValueError("estimated costs must be non-negative and finite")
    if not math.isfinite(safety_buffer_fraction) or not 0 <= safety_buffer_fraction < 1:
        raise ValueError("safety_buffer_fraction must be in [0, 1)")

    risk_per_contract = max_loss_per_contract + estimated_cost_per_contract
    usable_budget = budget.amount * (1 - safety_buffer_fraction)
    contracts = int(usable_budget // risk_per_contract)
    total_risk = contracts * risk_per_contract
    return SizingResult(
        contracts=contracts,
        planned_risk_per_contract=risk_per_contract,
        total_planned_risk=total_risk,
        unused_budget=budget.amount - total_risk,
    )


def stress_pnl(
    base_pnl: float,
    underlying_shock_pnl: float,
    volatility_shock_pnl: float,
    liquidity_slippage_cost: float,
    additional_costs: float = 0.0,
) -> float:
    """Combine supplied scenario components into a conservative net P&L."""
    values = (
        base_pnl,
        underlying_shock_pnl,
        volatility_shock_pnl,
        liquidity_slippage_cost,
        additional_costs,
    )
    if not all(math.isfinite(value) for value in values):
        raise ValueError("stress inputs must be finite")
    if liquidity_slippage_cost < 0 or additional_costs < 0:
        raise ValueError("costs cannot be negative")
    return (
        base_pnl
        + underlying_shock_pnl
        + volatility_shock_pnl
        - liquidity_slippage_cost
        - additional_costs
    )
