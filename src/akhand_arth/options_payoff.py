"""Deterministic expiry-payoff primitives for multi-leg option strategies.

This module models intrinsic payoff only. It does not estimate option Greeks,
margin, early assignment, taxes, or execution quality.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

OptionType = Literal["call", "put"]
PositionSide = Literal["buy", "sell"]


@dataclass(frozen=True)
class OptionLeg:
    option_type: OptionType
    side: PositionSide
    strike: float
    premium: float
    quantity: int = 1
    multiplier: float = 1.0

    def __post_init__(self) -> None:
        if self.option_type not in ("call", "put"):
            raise ValueError("option_type must be 'call' or 'put'")
        if self.side not in ("buy", "sell"):
            raise ValueError("side must be 'buy' or 'sell'")
        if self.strike <= 0 or self.premium < 0:
            raise ValueError("strike must be positive and premium non-negative")
        if self.quantity <= 0 or self.multiplier <= 0:
            raise ValueError("quantity and multiplier must be positive")

    @property
    def signed_quantity(self) -> int:
        return self.quantity if self.side == "buy" else -self.quantity


def leg_expiry_pnl(leg: OptionLeg, underlying_price: float) -> float:
    if underlying_price < 0:
        raise ValueError("underlying_price cannot be negative")
    intrinsic = (
        max(underlying_price - leg.strike, 0.0)
        if leg.option_type == "call"
        else max(leg.strike - underlying_price, 0.0)
    )
    unit_pnl = intrinsic - leg.premium
    return unit_pnl * leg.signed_quantity * leg.multiplier


def strategy_expiry_pnl(legs: Iterable[OptionLeg], underlying_price: float) -> float:
    legs = tuple(legs)
    if not legs:
        raise ValueError("at least one option leg is required")
    return sum(leg_expiry_pnl(leg, underlying_price) for leg in legs)


def payoff_curve(
    legs: Iterable[OptionLeg], underlying_prices: Iterable[float]
) -> list[dict[str, float]]:
    legs = tuple(legs)
    if not legs:
        raise ValueError("at least one option leg is required")
    return [
        {"underlying_price": float(price), "pnl": strategy_expiry_pnl(legs, float(price))}
        for price in underlying_prices
    ]


def breakeven_estimates(
    legs: Iterable[OptionLeg], lower: float, upper: float, steps: int = 2000
) -> list[float]:
    """Return grid-interpolated breakeven estimates over a bounded price interval."""
    legs = tuple(legs)
    if not legs:
        raise ValueError("at least one option leg is required")
    if lower < 0 or upper <= lower or steps < 2:
        raise ValueError("invalid search interval or steps")
    points = [lower + (upper - lower) * i / steps for i in range(steps + 1)]
    values = [strategy_expiry_pnl(legs, p) for p in points]
    roots: list[float] = []
    for i in range(steps):
        left, right = values[i], values[i + 1]
        if left == 0:
            roots.append(points[i])
        elif left * right < 0:
            fraction = abs(left) / (abs(left) + abs(right))
            roots.append(points[i] + fraction * (points[i + 1] - points[i]))
    if values[-1] == 0:
        roots.append(points[-1])
    return roots
