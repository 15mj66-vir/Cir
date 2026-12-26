"""Portfolio Greeks in rupees, and full revaluation under price and volatility shocks."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from ..options import black_scholes, implied_volatility

MIN_YEARS = 1e-6


@dataclass(frozen=True)
class Position:
    """``units`` is signed (lots x lot size). ``forward`` is the same-expiry futures price."""

    underlying: str
    kind: Literal["call", "put", "future"]
    units: float
    forward: float
    price: float
    strike: float = 0.0
    years: float = 0.0
    vol: float = 0.0


@dataclass(frozen=True)
class Exposure:
    """Rupee units, so different indices can be added together."""

    delta: float = 0.0  # P&L for a +1% move
    gamma: float = 0.0  # change in ``delta`` for a further +1% move
    theta: float = 0.0  # per calendar day
    vega: float = 0.0  # per +1 volatility point
    rho: float = 0.0  # per +1 percentage point

    def plus(self, o: Exposure, scale: float = 1.0) -> Exposure:
        return Exposure(
            self.delta + scale * o.delta, self.gamma + scale * o.gamma,
            self.theta + o.theta, self.vega + o.vega, self.rho + o.rho,
        )


def solve_vol(
    kind: Literal["call", "put"], price: float, forward: float, strike: float, years: float,
    rate: float,
) -> float:
    """Black-76: spot = forward and dividend yield = rate, so no dividend guess is needed."""
    return implied_volatility(kind, price, forward, strike, years, rate, rate)


def exposure(p: Position, rate: float) -> Exposure:
    f = p.forward
    if p.kind == "future":
        return Exposure(delta=p.units * f / 100)
    g = black_scholes(p.kind, f, p.strike, max(p.years, MIN_YEARS), rate, p.vol, rate)
    u = p.units
    return Exposure(
        u * g.delta * f / 100, u * g.gamma * (f / 100) ** 2, u * g.theta, u * g.vega,
        -u * g.price * p.years / 100,  # forward held fixed: only discounting moves
    )


def by_underlying(book: Sequence[Position], rate: float) -> dict[str, Exposure]:
    out: dict[str, Exposure] = {}
    for p in book:
        out[p.underlying] = out.get(p.underlying, Exposure()).plus(exposure(p, rate))
    return out


def portfolio_exposure(
    book: Sequence[Position], rate: float, beta: Mapping[str, float] | None = None
) -> Exposure:
    """Beta-weighted total: a +1% benchmark move is a +beta% move in each underlying."""
    total = Exposure()
    for name, e in by_underlying(book, rate).items():
        b = (beta or {}).get(name, 1.0)
        total = total.plus(replace(e, delta=e.delta * b, gamma=e.gamma * b * b))
    return total


def revalue(
    book: Sequence[Position], rate: float, move: float, vol_points: float = 0.0, days: float = 0.0,
    beta: Mapping[str, float] | None = None,
) -> float:
    """P&L from repricing every leg. ``move`` 0.05 is a +5% benchmark move."""
    pnl = 0.0
    for p in book:
        f = p.forward * (1 + move * (beta or {}).get(p.underlying, 1.0))
        if p.kind == "future":
            pnl += p.units * (f - p.forward)
            continue
        years = max(p.years - days / 365, MIN_YEARS)
        vol = max(p.vol + vol_points / 100, 0.01)
        new = black_scholes(p.kind, f, p.strike, years, rate, vol, rate).price
        old = black_scholes(p.kind, p.forward, p.strike, max(p.years, MIN_YEARS), rate, p.vol, rate)
        pnl += p.units * (new - old.price)
    return pnl


STRESS_GRID = tuple(
    (m, v) for m in (-0.10, -0.05, -0.03, 0.0, 0.03, 0.05, 0.10) for v in (-5.0, 0.0, 10.0)
)


def worst_case(
    book: Sequence[Position], rate: float, beta: Mapping[str, float] | None = None,
    grid: Sequence[tuple[float, float]] = STRESS_GRID,
) -> tuple[float, tuple[float, float]]:
    """(worst P&L, the scenario that caused it)."""
    return min((revalue(book, rate, m, v, 0.0, beta), (m, v)) for m, v in grid)
