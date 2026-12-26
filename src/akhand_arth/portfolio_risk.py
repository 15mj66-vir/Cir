"""Portfolio-level exposure, concentration and drawdown guardrails.

This is a deterministic pre-trade research gate. It never submits orders and
does not guarantee a maximum realized loss.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class PortfolioPosition:
    asset: str
    market_value: float
    risk_amount: float


@dataclass(frozen=True)
class PortfolioRiskLimits:
    capital: float
    max_asset_weight: float = 0.35
    max_gross_exposure_fraction: float = 1.0
    max_single_position_risk_fraction: float = 0.005
    max_total_open_risk_fraction: float = 0.01
    emergency_drawdown_fraction: float = 0.015


@dataclass(frozen=True)
class PortfolioRiskReport:
    allowed: bool
    gross_exposure: float
    gross_exposure_fraction: float
    total_open_risk: float
    total_open_risk_fraction: float
    current_drawdown_fraction: float
    asset_weights: Mapping[str, float]
    violations: tuple[str, ...]


def evaluate_portfolio_risk(
    positions: tuple[PortfolioPosition, ...],
    limits: PortfolioRiskLimits,
    *,
    current_equity: float,
    peak_equity: float,
) -> PortfolioRiskReport:
    """Evaluate open positions against concentration, risk and drawdown limits.

    Market value is absolute exposure. Risk amounts are planned loss estimates
    supplied by an upstream position-risk calculator, inclusive of estimated
    costs. Values must be finite and non-negative.
    """
    numeric = (
        limits.capital,
        limits.max_asset_weight,
        limits.max_gross_exposure_fraction,
        limits.max_single_position_risk_fraction,
        limits.max_total_open_risk_fraction,
        limits.emergency_drawdown_fraction,
        current_equity,
        peak_equity,
    )
    if any(not math.isfinite(value) for value in numeric):
        raise ValueError("portfolio risk inputs must be finite")
    if limits.capital <= 0 or current_equity < 0 or peak_equity <= 0:
        raise ValueError("capital and peak equity must be positive; equity non-negative")
    for value in (
        limits.max_asset_weight,
        limits.max_single_position_risk_fraction,
        limits.max_total_open_risk_fraction,
        limits.emergency_drawdown_fraction,
    ):
        if not 0 < value <= 1:
            raise ValueError("risk limits must be within (0, 1]")
    if not positions:
        return PortfolioRiskReport(
            True, 0.0, 0.0, 0.0, 0.0,
            max(0.0, (peak_equity - current_equity) / peak_equity),
            {}, (),
        )

    violations: list[str] = []
    totals: dict[str, float] = {}
    gross = 0.0
    total_risk = 0.0
    for position in positions:
        if not position.asset.strip():
            raise ValueError("position asset cannot be blank")
        if not math.isfinite(position.market_value) or position.market_value < 0:
            raise ValueError("market value must be finite and non-negative")
        if not math.isfinite(position.risk_amount) or position.risk_amount < 0:
            raise ValueError("risk amount must be finite and non-negative")
        totals[position.asset] = totals.get(position.asset, 0.0) + position.market_value
        gross += position.market_value
        total_risk += position.risk_amount
        if position.risk_amount > limits.capital * limits.max_single_position_risk_fraction:
            violations.append(f"{position.asset}: single-position planned risk limit exceeded")

    weights = {asset: value / limits.capital for asset, value in totals.items()}
    for asset, weight in weights.items():
        if weight > limits.max_asset_weight:
            violations.append(f"{asset}: asset concentration limit exceeded")
    gross_fraction = gross / limits.capital
    if gross_fraction > limits.max_gross_exposure_fraction:
        violations.append("gross exposure limit exceeded")
    if total_risk > limits.capital * limits.max_total_open_risk_fraction:
        violations.append("total open planned risk limit exceeded")
    drawdown = max(0.0, (peak_equity - current_equity) / peak_equity)
    if drawdown + 1e-12 >= limits.emergency_drawdown_fraction:
        violations.append("emergency drawdown threshold reached; block new risk")

    return PortfolioRiskReport(
        allowed=not violations,
        gross_exposure=gross,
        gross_exposure_fraction=gross_fraction,
        total_open_risk=total_risk,
        total_open_risk_fraction=total_risk / limits.capital,
        current_drawdown_fraction=drawdown,
        asset_weights=weights,
        violations=tuple(violations),
    )
