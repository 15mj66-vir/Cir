"""Paper fills that walk the real order book. The last traded price is never a fill."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..contracts import Side
from ..market_data import DepthSnapshot


@dataclass(frozen=True)
class Fill:
    units: float
    average: float
    status: str  # filled, partial, rejected
    reason: str = ""


def simulate_fill(
    book: DepthSnapshot,
    side: Side,
    units: float,
    lot: float,
    now: datetime,
    limit: float | None = None,
    participation: float = 0.5,
    max_age: timedelta = timedelta(seconds=5),
) -> Fill:
    """Take at most ``participation`` of each level: others are in the queue too."""
    if units <= 0 or lot <= 0 or units % lot:
        return Fill(0, 0, "rejected", "quantity is not a whole number of lots")
    age = now - book.metadata.event_time
    if not timedelta(0) <= age <= max_age:
        return Fill(0, 0, "rejected", "order book is stale")
    levels = book.asks if side is Side.BUY else book.bids
    if not book.bids or not book.asks or book.bids[0].price >= book.asks[0].price:
        return Fill(0, 0, "rejected", "order book is one-sided or crossed")
    done = paid = 0.0
    for level in levels:
        if limit is not None and (
            level.price > limit if side is Side.BUY else level.price < limit
        ):
            break
        take = min(units - done, level.quantity * participation)
        done += take
        paid += take * level.price
        if done >= units:
            break
    whole = done - done % lot
    if whole <= 0:
        return Fill(0, 0, "rejected", "not enough depth at this price")
    return Fill(whole, paid / done, "filled" if whole == units else "partial")
