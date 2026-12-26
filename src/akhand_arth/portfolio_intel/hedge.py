"""Dynamic hedging: when to act (band, hysteresis, minimum gap) and what to do."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from .greeks import Position, portfolio_exposure, worst_case


@dataclass(frozen=True)
class HedgePolicy:
    """Bands are rupees of P&L per +1% index move."""

    outer: float  # act when |delta| is above this
    inner: float  # and bring it back inside this (hysteresis)
    min_gap: int = 1  # sessions between rebalances
    urgent: float | None = None  # ignores min_gap; default is twice the outer band

    def __post_init__(self) -> None:
        if not 0 <= self.inner < self.outer:
            raise ValueError("need 0 <= inner < outer")

    def due(self, delta: float, sessions_since: int | None) -> bool:
        if abs(delta) <= self.outer:
            return False
        limit = 2 * self.outer if self.urgent is None else self.urgent
        return sessions_since is None or sessions_since >= self.min_gap or abs(delta) > limit


def futures_lots(delta: float, forward: float, lot: float, inner: float = 0.0) -> int:
    """Smallest signed number of lots that puts |delta| inside ``inner`` (or nearest to zero)."""
    per_lot = forward * lot / 100
    nearest = round(-delta / per_lot)
    step = 1 if nearest > 0 else -1
    for lots in range(0, nearest + step, step):
        if abs(delta + lots * per_lot) <= inner:
            return lots
    return nearest


@dataclass(frozen=True)
class Choice:
    name: str
    orders: tuple[Position, ...]
    cost: float
    delta: float
    gamma: float
    vega: float
    worst_loss: float
    complete: bool  # False when gamma or vega risk is left as it was


def rank_hedges(
    book: Sequence[Position],
    candidates: Mapping[str, tuple[Sequence[Position], float]],
    rate: float,
    max_abs_delta: float,
    beta: Mapping[str, float] | None = None,
) -> list[Choice]:
    """Compare futures, options and position reduction after adding each to the whole book.

    Sorted by worst-case loss plus cost, among those meeting the delta limit first. A futures
    hedge fixes delta only, so it is flagged as incomplete when the book carries gamma or vega.
    """
    base = portfolio_exposure(book, rate, beta)
    out = []
    for name, (orders, cost) in {"no hedge": ((), 0.0), **candidates}.items():
        new = [*book, *orders]
        e = portfolio_exposure(new, rate, beta)
        loss = max(0.0, -worst_case(new, rate, beta)[0])
        same = abs(e.gamma) >= 0.75 * abs(base.gamma) and abs(e.vega) >= 0.75 * abs(base.vega)
        carries = abs(base.gamma) > 1e-9 or abs(base.vega) > 1e-9
        out.append(
            Choice(name, tuple(orders), cost, e.delta, e.gamma, e.vega, loss,
                   not (carries and same) and abs(e.delta) <= max_abs_delta)
        )
    return sorted(out, key=lambda c: (abs(c.delta) > max_abs_delta, c.worst_loss + c.cost))


def reduction(book: Sequence[Position], fraction: float) -> tuple[Position, ...]:
    """Orders that close ``fraction`` of every leg."""
    if not 0 < fraction <= 1:
        raise ValueError("fraction must be in (0, 1]")
    return tuple(replace(p, units=-p.units * fraction) for p in book)

