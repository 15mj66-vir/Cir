"""Every open paper position seen as one book: Greeks, risk shares, hedge plan, Guardian veto.

Completes the six-engine plan next to the correlation and minimum-variance engines. Nothing here
can submit, enlarge or close a position: the hedge is a plan and the Guardian can only refuse.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, sqrt

from ..contracts import Side
from ..options import OptionKind, black_scholes
from .correlation import correlation, covariance

EMERGENCY_FRACTION = 0.015


@dataclass(frozen=True)
class BookPosition:
    """One position in rupees. Gamma is spot² × gamma × units, so P&L = delta·r + ½·gamma·r²."""

    name: str
    returns: tuple[float, ...]
    delta_inr: float
    gamma_inr: float = 0.0
    theta_inr: float = 0.0
    vega_inr: float = 0.0
    max_loss_inr: float | None = None

    def __post_init__(self) -> None:
        numbers = (self.delta_inr, self.gamma_inr, self.theta_inr, self.vega_inr, *self.returns)
        if not self.name.strip() or not all(isfinite(v) for v in numbers):
            raise ValueError("a position needs a name and finite numbers")
        if self.max_loss_inr is not None and self.max_loss_inr < 0:
            raise ValueError("max_loss_inr is a positive amount")


@dataclass(frozen=True)
class OptionLeg:
    kind: OptionKind
    side: Side
    strike: float
    units: float
    vol: float
    years: float


def option_position(
    name: str,
    returns: Sequence[float],
    spot: float,
    legs: Sequence[OptionLeg],
    *,
    rate: float = 0.06,
    max_loss_inr: float | None = None,
) -> BookPosition:
    """Sum the Greeks of all legs on one underlying into a single rupee position."""
    if not legs:
        raise ValueError("at least one leg is required")
    delta = gamma = theta = vega = 0.0
    for leg in legs:
        g = black_scholes(leg.kind, spot, leg.strike, leg.years, rate, leg.vol)
        q = leg.units * (1 if leg.side is Side.BUY else -1)
        delta += g.delta * q
        gamma += g.gamma * q
        theta += g.theta * q
        vega += g.vega * q
    return BookPosition(
        name, tuple(returns), delta * spot, gamma * spot * spot, theta, vega, max_loss_inr
    )


@dataclass(frozen=True)
class BookRisk:
    observations: int
    one_in_twenty_loss_inr: float
    worst_loss_inr: float
    index_equivalent_inr: float
    average_correlation: float | None
    risk_share: dict[str, float]
    delta_inr: float
    gamma_inr_per_1pct: float
    theta_inr: float
    vega_inr: float
    linear_pnl: tuple[float, ...]
    index_returns: tuple[float, ...]


def assess_book(
    positions: Sequence[BookPosition],
    index_returns: Sequence[float],
    *,
    minimum_observations: int = 60,
) -> BookRisk:
    """Apply every past day's move to today's positions. Dates must already be aligned."""
    days = len(index_returns)
    if not positions:
        raise ValueError("the book is empty")
    if days < minimum_observations or any(len(p.returns) != days for p in positions):
        raise ValueError("every position needs the index's days, and enough of them")
    pnl = []
    for p in positions:
        row = [p.delta_inr * r + 0.5 * p.gamma_inr * r * r for r in p.returns]
        if p.max_loss_inr is not None:
            row = [max(v, -p.max_loss_inr) for v in row]
        pnl.append(row)
    total = [sum(day) for day in zip(*pnl, strict=True)]
    linear = [sum(p.delta_inr * p.returns[t] for p in positions) for t in range(days)]
    variance = covariance(total, total)
    index_variance = covariance(index_returns, index_returns)
    if index_variance <= 0:
        raise ValueError("index returns do not move")
    share: dict[str, float] = {}
    for p, row in zip(positions, pnl, strict=True):
        part = covariance(row, total) / variance if variance > 0 else 0.0
        share[p.name] = share.get(p.name, 0.0) + part
    pairs = [
        correlation(a.returns, b.returns)
        for i, a in enumerate(positions)
        for b in positions[:i]
        if len(set(a.returns)) > 1 and len(set(b.returns)) > 1
    ]
    ordered = sorted(total)
    return BookRisk(
        observations=days,
        one_in_twenty_loss_inr=max(0.0, -ordered[int(0.05 * (days - 1))]),
        worst_loss_inr=max(0.0, -ordered[0]),
        index_equivalent_inr=covariance(linear, index_returns) / index_variance,
        average_correlation=sum(pairs) / len(pairs) if pairs else None,
        risk_share=share,
        delta_inr=sum(p.delta_inr for p in positions),
        gamma_inr_per_1pct=0.5 * sum(p.gamma_inr for p in positions) * 1e-4,
        theta_inr=sum(p.theta_inr for p in positions),
        vega_inr=sum(p.vega_inr for p in positions),
        linear_pnl=tuple(linear),
        index_returns=tuple(index_returns),
    )


@dataclass(frozen=True)
class HedgePlan:
    """Whole index-future lots; positive means sell. A plan for a Yes/No, never an order."""

    lots_to_sell: int
    remaining_index_equivalent_inr: float
    unseen_volatility_cut: float
    changed: bool


def plan_hedge(
    risk: BookRisk, lot_value_inr: float, *, current_lots_sold: int = 0, band: float = 0.6
) -> HedgePlan:
    """Rebalance only when the unhedged index part leaves the band, given in lots.

    The volatility cut is measured on the later half of the days, with the hedge ratio
    estimated from the earlier half.
    """
    if lot_value_inr <= 0:
        raise ValueError("lot_value_inr must be positive")
    if band < 0.5:
        raise ValueError("a band under half a lot would flip the hedge back and forth")
    exposure = risk.index_equivalent_inr / lot_value_inr
    keep = abs(exposure - current_lots_sold) <= band
    lots = current_lots_sold if keep else round(exposure)
    half = risk.observations // 2
    y, x = risk.linear_pnl, risk.index_returns
    ratio = covariance(y[:half], x[:half]) / covariance(x[:half], x[:half])
    later = covariance(y[half:], y[half:])
    rest = [a - ratio * b for a, b in zip(y[half:], x[half:], strict=True)]
    cut = 1 - sqrt(covariance(rest, rest) / later) if later > 0 else 0.0
    return HedgePlan(
        lots, risk.index_equivalent_inr - lots * lot_value_inr, cut, lots != current_lots_sold
    )


def guardian_veto(
    after: BookRisk,
    capital_inr: float,
    before: BookRisk | None = None,
    *,
    limit_fraction: float = EMERGENCY_FRACTION,
) -> str | None:
    """Reason to refuse a new position, or None. A position that lowers the loss always passes."""
    if capital_inr <= 0 or not 0 < limit_fraction <= EMERGENCY_FRACTION:
        raise ValueError("capital must be positive and the limit at most the emergency fraction")
    loss, limit = after.one_in_twenty_loss_inr, capital_inr * limit_fraction
    if loss <= limit or (before is not None and loss <= before.one_in_twenty_loss_inr):
        return None
    return f"one-in-twenty-day loss of the whole book {loss:,.0f} exceeds the limit {limit:,.0f}"
