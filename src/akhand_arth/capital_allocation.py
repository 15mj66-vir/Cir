"""Constrained, long-only capital allocation from minimum-variance targets.

This module produces proposed paper/research allocations only. It does not
place orders and fails closed when existing portfolio risk is already breached.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from akhand_arth.portfolio_risk import (
    PortfolioPosition,
    PortfolioRiskLimits,
    evaluate_portfolio_risk,
)


@dataclass(frozen=True)
class AllocationCandidate:
    asset: str
    minimum_variance_weight: float
    planned_risk_fraction: float
    liquidity_capacity: float


@dataclass(frozen=True)
class CapitalAllocationConstraints:
    capital: float
    cash_reserve_fraction: float = 0.10
    max_asset_weight: float = 0.35
    max_gross_exposure_fraction: float = 1.0
    max_single_position_risk_fraction: float = 0.005
    max_total_open_risk_fraction: float = 0.01
    emergency_drawdown_fraction: float = 0.015


@dataclass(frozen=True)
class AssetAllocation:
    asset: str
    target_weight: float
    allocation_amount: float
    planned_risk_amount: float
    liquidity_capacity: float


@dataclass(frozen=True)
class CapitalAllocationReport:
    allowed: bool
    capital: float
    reserved_cash: float
    existing_exposure: float
    proposed_exposure: float
    remaining_cash: float
    total_planned_risk: float
    allocations: Mapping[str, AssetAllocation]
    violations: tuple[str, ...]


def _validate_candidate(candidate: AllocationCandidate) -> None:
    if not candidate.asset.strip():
        raise ValueError("asset identifier cannot be blank")
    values = (
        candidate.minimum_variance_weight,
        candidate.planned_risk_fraction,
        candidate.liquidity_capacity,
    )
    if any(not math.isfinite(value) for value in values):
        raise ValueError("candidate values must be finite")
    if candidate.minimum_variance_weight < 0:
        raise ValueError("minimum-variance weights cannot be negative")
    if candidate.planned_risk_fraction <= 0:
        raise ValueError("planned risk fraction must be positive")
    if candidate.liquidity_capacity < 0:
        raise ValueError("liquidity capacity cannot be negative")


def build_capital_allocation(
    candidates: tuple[AllocationCandidate, ...],
    constraints: CapitalAllocationConstraints,
    *,
    existing_positions: tuple[PortfolioPosition, ...] = (),
    current_equity: float,
    peak_equity: float,
) -> CapitalAllocationReport:
    """Allocate available capital under cash, liquidity, concentration and risk caps.

    Minimum-variance weights are treated as relative preferences and are
    renormalized across candidates. Existing asset exposure and risk consume
    the same per-asset and portfolio budgets. No leverage or short allocation
    is allowed. Candidate liquidity_capacity is a hard notional ceiling.
    """
    numeric = (
        constraints.capital,
        constraints.cash_reserve_fraction,
        constraints.max_asset_weight,
        constraints.max_gross_exposure_fraction,
        constraints.max_single_position_risk_fraction,
        constraints.max_total_open_risk_fraction,
        constraints.emergency_drawdown_fraction,
    )
    if any(not math.isfinite(value) for value in numeric):
        raise ValueError("allocation constraints must be finite")
    if constraints.capital <= 0:
        raise ValueError("capital must be positive")
    if not 0 <= constraints.cash_reserve_fraction < 1:
        raise ValueError("cash reserve fraction must be within [0, 1)")
    for value in (
        constraints.max_asset_weight,
        constraints.max_gross_exposure_fraction,
        constraints.max_single_position_risk_fraction,
        constraints.max_total_open_risk_fraction,
        constraints.emergency_drawdown_fraction,
    ):
        if not 0 < value <= 1:
            raise ValueError("allocation limits must be within (0, 1]")
    if not candidates:
        raise ValueError("at least one allocation candidate is required")
    for candidate in candidates:
        _validate_candidate(candidate)
    names = [candidate.asset for candidate in candidates]
    if len(names) != len(set(names)):
        raise ValueError("candidate asset identifiers must be unique")
    weight_sum = sum(candidate.minimum_variance_weight for candidate in candidates)
    if weight_sum <= 0:
        raise ValueError("minimum-variance weights must have a positive sum")

    risk_limits = PortfolioRiskLimits(
        capital=constraints.capital,
        max_asset_weight=constraints.max_asset_weight,
        max_gross_exposure_fraction=constraints.max_gross_exposure_fraction,
        max_single_position_risk_fraction=constraints.max_single_position_risk_fraction,
        max_total_open_risk_fraction=constraints.max_total_open_risk_fraction,
        emergency_drawdown_fraction=constraints.emergency_drawdown_fraction,
    )
    existing = evaluate_portfolio_risk(
        existing_positions,
        risk_limits,
        current_equity=current_equity,
        peak_equity=peak_equity,
    )
    reserve = constraints.capital * constraints.cash_reserve_fraction
    if not existing.allowed:
        return CapitalAllocationReport(
            False,
            constraints.capital,
            reserve,
            existing.gross_exposure,
            0.0,
            max(0.0, constraints.capital - existing.gross_exposure),
            existing.total_open_risk,
            {},
            tuple(f"existing portfolio: {item}" for item in existing.violations),
        )

    existing_by_asset: dict[str, tuple[float, float]] = {}
    for position in existing_positions:
        exposure, risk = existing_by_asset.get(position.asset, (0.0, 0.0))
        existing_by_asset[position.asset] = (
            exposure + position.market_value,
            risk + position.risk_amount,
        )

    gross_limit = constraints.capital * constraints.max_gross_exposure_fraction
    gross_room = max(0.0, gross_limit - existing.gross_exposure - reserve)
    cash_room = max(0.0, constraints.capital - existing.gross_exposure - reserve)
    risk_room = max(
        0.0,
        constraints.capital * constraints.max_total_open_risk_fraction
        - existing.total_open_risk,
    )
    remaining = min(gross_room, cash_room)
    caps: dict[str, float] = {}
    for candidate in candidates:
        current_exposure, current_risk = existing_by_asset.get(candidate.asset, (0.0, 0.0))
        concentration_room = max(
            0.0,
            constraints.capital * constraints.max_asset_weight - current_exposure,
        )
        single_risk_room = max(
            0.0,
            constraints.capital * constraints.max_single_position_risk_fraction
            - current_risk,
        )
        risk_capacity = single_risk_room / candidate.planned_risk_fraction
        caps[candidate.asset] = min(
            candidate.liquidity_capacity,
            concentration_room,
            risk_capacity,
        )

    # Capped weighted water-filling preserves relative optimizer preferences.
    weights = {
        candidate.asset: candidate.minimum_variance_weight / weight_sum
        for candidate in candidates
    }
    amounts = {candidate.asset: 0.0 for candidate in candidates}
    active = {candidate.asset for candidate in candidates if caps[candidate.asset] > 0}
    for _ in range(len(candidates) + 1):
        if remaining <= 1e-9 or not active:
            break
        active_weight = sum(weights[asset] for asset in active)
        if active_weight <= 0:
            break
        proposed = {
            asset: remaining * weights[asset] / active_weight for asset in active
        }
        saturated = {
            asset for asset in active
            if proposed[asset] >= caps[asset] - amounts[asset]
        }
        if not saturated:
            for asset, amount in proposed.items():
                amounts[asset] += amount
            remaining = 0.0
            break
        for asset in saturated:
            amount = max(0.0, caps[asset] - amounts[asset])
            amounts[asset] += amount
            remaining -= amount
            active.remove(asset)

    # Enforce the remaining aggregate risk budget across all proposed assets.
    proposed_risk_before_scale = sum(
        amounts[candidate.asset] * candidate.planned_risk_fraction
        for candidate in candidates
    )
    if proposed_risk_before_scale > risk_room and proposed_risk_before_scale > 0:
        scale = risk_room / proposed_risk_before_scale
        for asset in amounts:
            amounts[asset] *= scale

    allocation_map: dict[str, AssetAllocation] = {}
    proposed_total = 0.0
    proposed_risk = existing.total_open_risk
    candidate_by_name = {candidate.asset: candidate for candidate in candidates}
    for asset, amount in amounts.items():
        if amount <= 1e-9:
            continue
        candidate = candidate_by_name[asset]
        risk_amount = amount * candidate.planned_risk_fraction
        proposed_total += amount
        proposed_risk += risk_amount
        allocation_map[asset] = AssetAllocation(
            asset=asset,
            target_weight=amount / constraints.capital,
            allocation_amount=amount,
            planned_risk_amount=risk_amount,
            liquidity_capacity=candidate.liquidity_capacity,
        )

    violations: list[str] = []
    if proposed_risk > constraints.capital * constraints.max_total_open_risk_fraction + 1e-7:
        violations.append("proposed aggregate planned risk exceeds portfolio budget")
    if proposed_total + existing.gross_exposure > gross_limit + 1e-7:
        violations.append("proposed gross exposure exceeds portfolio limit")
    return CapitalAllocationReport(
        allowed=not violations,
        capital=constraints.capital,
        reserved_cash=reserve,
        existing_exposure=existing.gross_exposure,
        proposed_exposure=proposed_total,
        remaining_cash=max(
            0.0, constraints.capital - existing.gross_exposure - proposed_total
        ),
        total_planned_risk=proposed_risk,
        allocations=allocation_map,
        violations=tuple(violations),
    )
