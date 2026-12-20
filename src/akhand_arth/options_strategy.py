"""Integrated option strategy analysis: expiry payoff, Greeks and stress repricing.

Leg/position alignment is explicit; this module does not produce orders or
claim that model marks are executable.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from akhand_arth.options_payoff import (
    OptionLeg,
    breakeven_estimates,
    payoff_curve,
)
from akhand_arth.options_portfolio import (
    OptionPosition,
    PortfolioGreekReport,
    aggregate_portfolio_greeks,
    portfolio_scenario_pnl,
)
from akhand_arth.options_risk import RiskBudget, SizingResult, size_defined_risk_position


@dataclass(frozen=True)
class ScenarioShock:
    name: str
    spot_fraction: float
    volatility_absolute: float
    elapsed_days: float = 0.0


@dataclass(frozen=True)
class OptionStrategyAnalysis:
    strategy_name: str
    payoff: tuple[dict[str, float], ...]
    breakevens: tuple[float, ...]
    portfolio_greeks: PortfolioGreekReport
    scenario_pnl: dict[str, float]


def _validate_leg_alignment(
    legs: tuple[OptionLeg, ...], positions: tuple[OptionPosition, ...]
) -> None:
    if not legs or len(legs) != len(positions):
        raise ValueError("provide one market-data position for each option leg")
    for index, (leg, position) in enumerate(zip(legs, positions, strict=True)):
        expected_quantity = leg.quantity if leg.side == "buy" else -leg.quantity
        if (
            leg.option_type != position.kind
            or leg.strike != position.strike
            or expected_quantity != position.signed_quantity
            or leg.multiplier != position.multiplier
        ):
            raise ValueError(f"option leg and market position mismatch at index {index}")


def analyze_option_strategy(
    strategy_name: str,
    legs: tuple[OptionLeg, ...] | list[OptionLeg],
    positions: tuple[OptionPosition, ...] | list[OptionPosition],
    as_of: datetime,
    underlying_prices: tuple[float, ...] | list[float],
    scenario_shocks: tuple[ScenarioShock, ...] | list[ScenarioShock] = (),
    breakeven_lower: float = 0.0,
    breakeven_upper: float | None = None,
    max_quote_age: timedelta = timedelta(seconds=30),
) -> OptionStrategyAnalysis:
    """Join each payoff leg to its sourced market position and analyze risk."""
    if not strategy_name.strip():
        raise ValueError("strategy_name is required")
    leg_tuple, position_tuple = tuple(legs), tuple(positions)
    _validate_leg_alignment(leg_tuple, position_tuple)
    if not underlying_prices:
        raise ValueError("underlying_prices must not be empty")
    upper = breakeven_upper
    if upper is None:
        upper = max(position.spot for position in position_tuple) * 2.0
    if upper <= breakeven_lower:
        raise ValueError("breakeven_upper must exceed breakeven_lower")

    greek_report = aggregate_portfolio_greeks(
        position_tuple, as_of, max_quote_age=max_quote_age
    )
    scenario_results: dict[str, float] = {}
    for shock in scenario_shocks:
        if not shock.name.strip() or shock.name in scenario_results:
            raise ValueError("scenario names must be non-empty and unique")
        scenario_results[shock.name] = portfolio_scenario_pnl(
            position_tuple,
            shock.spot_fraction,
            shock.volatility_absolute,
            shock.elapsed_days,
        )

    return OptionStrategyAnalysis(
        strategy_name=strategy_name,
        payoff=tuple(payoff_curve(leg_tuple, underlying_prices)),
        breakevens=tuple(
            breakeven_estimates(
                leg_tuple, breakeven_lower, upper
            )
        ),
        portfolio_greeks=greek_report,
        scenario_pnl=scenario_results,
    )


def size_option_strategy(
    capital: float,
    max_loss_per_strategy_unit: float,
    estimated_round_trip_cost_per_unit: float,
    risk_fraction: float = 0.005,
    safety_buffer_fraction: float = 0.10,
) -> SizingResult:
    """Size whole strategy units against the hard 0.5% per-trade risk ceiling.

    Max loss and costs must be independently calculated/verified by the caller.
    The function deliberately does not infer broker margin or execution fills.
    """
    budget = RiskBudget(capital=capital, risk_fraction=risk_fraction)
    return size_defined_risk_position(
        budget,
        max_loss_per_contract=max_loss_per_strategy_unit,
        estimated_cost_per_contract=estimated_round_trip_cost_per_unit,
        safety_buffer_fraction=safety_buffer_fraction,
    )
