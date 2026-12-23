"""European option pricing, Greeks, implied volatility and multi-leg payoff."""

from __future__ import annotations

from collections.abc import Sequence
from math import erf, exp, inf, log, pi, sqrt
from typing import Literal

from pydantic import Field

from .contracts import Contract, Side

OptionKind = Literal["call", "put"]


class Greeks(Contract):
    price: float
    delta: float
    gamma: float
    theta: float  # per calendar day
    vega: float  # per 1 volatility point
    rho: float  # per 1 percentage point


def _cdf(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def _pdf(x: float) -> float:
    return exp(-x * x / 2) / sqrt(2 * pi)


def black_scholes(
    kind: OptionKind,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    vol: float,
    dividend: float = 0.0,
) -> Greeks:
    if min(spot, strike, years, vol) <= 0:
        raise ValueError("spot, strike, years and vol must be positive")
    root = sqrt(years)
    d1 = (log(spot / strike) + (rate - dividend + vol * vol / 2) * years) / (vol * root)
    d2 = d1 - vol * root
    df, dq = exp(-rate * years), exp(-dividend * years)
    s = 1 if kind == "call" else -1
    decay = -spot * dq * _pdf(d1) * vol / (2 * root)
    carry = s * (dividend * spot * dq * _cdf(s * d1) - rate * strike * df * _cdf(s * d2))
    return Greeks(
        price=s * (spot * dq * _cdf(s * d1) - strike * df * _cdf(s * d2)),
        delta=s * dq * _cdf(s * d1),
        gamma=dq * _pdf(d1) / (spot * vol * root),
        theta=(decay + carry) / 365,
        vega=spot * dq * _pdf(d1) * root / 100,
        rho=s * strike * years * df * _cdf(s * d2) / 100,
    )


def implied_volatility(
    kind: OptionKind,
    price: float,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    dividend: float = 0.0,
) -> float:
    """Bisection. Raises when no volatility between 0.01% and 1000% explains the price."""
    low, high = 1e-4, 10.0

    def value(vol: float) -> float:
        return black_scholes(kind, spot, strike, years, rate, vol, dividend).price

    if not value(low) < price < value(high):
        raise ValueError("price is outside the no-arbitrage range")
    for _ in range(100):
        mid = (low + high) / 2
        low, high = (mid, high) if value(mid) < price else (low, mid)
    return (low + high) / 2


class Leg(Contract):
    kind: Literal["call", "put", "future"]
    side: Side
    price: float = Field(gt=0, description="Premium, or the futures entry price")
    strike: float = Field(default=0, ge=0)
    units: float = Field(gt=0)


class Payoff(Contract):
    max_profit: float | None  # None means unlimited
    max_loss: float | None  # None means unlimited; otherwise zero or negative
    breakevens: tuple[float, ...]


def pnl_at_expiry(legs: Sequence[Leg], spot: float) -> float:
    total = 0.0
    for leg in legs:
        if leg.kind == "future":
            value = spot
        elif leg.kind == "call":
            value = max(spot - leg.strike, 0)
        else:
            value = max(leg.strike - spot, 0)
        total += (value - leg.price) * leg.units * (1 if leg.side is Side.BUY else -1)
    return total


def analyse_payoff(legs: Sequence[Leg], costs: float = 0.0) -> Payoff:
    """Exact for single-expiry structures: payoff is linear between strikes."""
    if not legs:
        raise ValueError("at least one leg is required")
    if any(leg.kind != "future" and leg.strike <= 0 for leg in legs):
        raise ValueError("options need a strike")
    knots = [0.0, *sorted({leg.strike for leg in legs if leg.kind != "future"})]
    values = [pnl_at_expiry(legs, k) - costs for k in knots]
    slope = sum(
        leg.units * (1 if leg.side is Side.BUY else -1) for leg in legs if leg.kind != "put"
    )
    crossings: set[float] = set()
    for (x0, y0), (x1, y1) in zip(
        zip(knots, values, strict=True), list(zip(knots, values, strict=True))[1:], strict=False
    ):
        if y0 * y1 < 0:
            crossings.add(x0 + (x1 - x0) * y0 / (y0 - y1))
    crossings |= {k for k, v in zip(knots, values, strict=True) if v == 0 and k > 0}
    if slope and -values[-1] / slope > 0:
        crossings.add(knots[-1] - values[-1] / slope)
    return Payoff(
        max_profit=None if slope > 0 else max(values),
        max_loss=None if slope < 0 else min(0.0, *values),
        breakevens=tuple(sorted(round(x, 6) for x in crossings)),
    )


def model_probability_of_profit(
    legs: Sequence[Leg], spot: float, years: float, rate: float, vol: float, costs: float = 0.0
) -> float:
    """Lognormal model estimate, not a win rate. Real returns have fatter tails."""
    if min(spot, years, vol) <= 0:
        raise ValueError("spot, years and vol must be positive")
    edges = [0.0, *analyse_payoff(legs, costs).breakevens, inf]

    def below(x: float) -> float:
        if x in (0.0, inf):
            return 0.0 if x == 0.0 else 1.0
        return _cdf((log(x / spot) - (rate - vol * vol / 2) * years) / (vol * sqrt(years)))

    total = 0.0
    for a, b in zip(edges, edges[1:], strict=False):
        probe = (a + b) / 2 if b != inf else max(a, spot) * 2
        if pnl_at_expiry(legs, probe) - costs > 0:
            total += below(b) - below(a)
    return total
