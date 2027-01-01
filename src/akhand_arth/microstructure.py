"""Order-flow features from the depth a feed actually supplies.

These describe visible depth and prints only. They cannot see hidden or off-feed orders,
and absorption is a proxy, not proof of institutional activity.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import isfinite
from statistics import fmean

from .contracts import Contract, Side
from .market_data import DepthSnapshot, TradeEvent


class FlowFeatures(Contract):
    mid: float
    microprice: float
    spread_bps: float
    depth_imbalance: float  # -1 all asks .. +1 all bids
    order_flow_imbalance: float  # change in best-level size, normalised to -1..+1
    cumulative_delta: float  # buyer minus seller initiated volume
    delta_ratio: float
    unclassified_ratio: float
    absorption: Side | None  # side whose resting orders absorbed the flow


def classify(trade: TradeEvent, book: DepthSnapshot | None) -> Side | None:
    """Use the feed's aggressor flag, else the quote rule."""
    if trade.aggressor_side != "unknown":
        return Side(trade.aggressor_side)
    if book is None or not book.bids or not book.asks:
        return None
    mid = (book.bids[0].price + book.asks[0].price) / 2
    if trade.price == mid:
        return None
    return Side.BUY if trade.price > mid else Side.SELL


def _ofi(books: Sequence[DepthSnapshot]) -> float:
    """Best-level order-flow imbalance (Cont, Kukanov and Stoikov)."""
    net = gross = 0.0
    for a, b in zip(books, books[1:], strict=False):
        pb, qb, pa, qa = a.bids[0].price, a.bids[0].quantity, a.asks[0].price, a.asks[0].quantity
        nb, sb, na, sa = b.bids[0].price, b.bids[0].quantity, b.asks[0].price, b.asks[0].quantity
        bid = (sb if nb >= pb else 0.0) - (qb if nb <= pb else 0.0)
        ask = (sa if na <= pa else 0.0) - (qa if na >= pa else 0.0)
        net += bid - ask
        gross += abs(bid) + abs(ask)
    return net / gross if gross else 0.0


def compute_features(
    books: Sequence[DepthSnapshot],
    trades: Sequence[TradeEvent],
    depth: int = 5,
    absorption_ratio: float = 0.4,
    absorption_move_bps: float = 2.0,
) -> FlowFeatures:
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
        raise ValueError("depth must be a positive integer")
    if (
        isinstance(absorption_ratio, bool)
        or not isinstance(absorption_ratio, (int, float))
        or not isfinite(absorption_ratio)
        or not 0 <= absorption_ratio <= 1
    ):
        raise ValueError("absorption_ratio must be finite and between 0 and 1")
    if (
        isinstance(absorption_move_bps, bool)
        or not isinstance(absorption_move_bps, (int, float))
        or not isfinite(absorption_move_bps)
        or absorption_move_bps < 0
    ):
        raise ValueError("absorption_move_bps must be finite and non-negative")
    if not books or any(
        not b.bids or not b.asks or not b.bids[0].quantity or not b.asks[0].quantity for b in books
    ):
        raise ValueError("two-sided books are required")
    first, last = books[0], books[-1]
    identity = (first.metadata.instrument_id, first.metadata.venue)
    if any((book.metadata.instrument_id, book.metadata.venue) != identity for book in books):
        raise ValueError("books must use the same instrument and venue")
    if any(
        current.metadata.event_time < previous.metadata.event_time
        for previous, current in zip(books, books[1:], strict=False)
    ):
        raise ValueError("books must be ordered by event_time")
    if any(
        (trade.metadata.instrument_id, trade.metadata.venue) != identity
        for trade in trades
    ):
        raise ValueError("trades must match the book instrument and venue")
    if any(
        current.metadata.event_time < previous.metadata.event_time
        for previous, current in zip(trades, trades[1:], strict=False)
    ):
        raise ValueError("trades must be ordered by event_time")
    bid, ask = last.bids[0], last.asks[0]
    mid = (bid.price + ask.price) / 2
    bids, asks = (
        sum(x.quantity for x in last.bids[:depth]),
        sum(x.quantity for x in last.asks[:depth]),
    )

    buy = sell = unknown = 0.0
    index, quote = 0, None
    for t in trades:
        while index < len(books) and books[index].metadata.event_time <= t.metadata.event_time:
            quote = books[index]
            index += 1
        side = classify(t, quote)
        if side is Side.BUY:
            buy += t.quantity
        elif side is Side.SELL:
            sell += t.quantity
        else:
            unknown += t.quantity
    total = buy + sell + unknown
    ratio = (buy - sell) / total if total else 0.0

    start = (first.bids[0].price + first.asks[0].price) / 2
    move = (mid - start) / start * 1e4
    absorbed = None
    if ratio <= -absorption_ratio and move >= -absorption_move_bps:
        absorbed = Side.BUY
    elif ratio >= absorption_ratio and move <= absorption_move_bps:
        absorbed = Side.SELL
    return FlowFeatures(
        mid=mid,
        microprice=(bid.price * ask.quantity + ask.price * bid.quantity)
        / (bid.quantity + ask.quantity),
        spread_bps=(ask.price - bid.price) / mid * 1e4,
        depth_imbalance=(bids - asks) / (bids + asks),
        order_flow_imbalance=_ofi(books),
        cumulative_delta=buy - sell,
        delta_ratio=ratio,
        unclassified_ratio=unknown / total if total else 0.0,
        absorption=absorbed,
    )


def average_spread_bps(books: Sequence[DepthSnapshot]) -> float:
    return fmean(
        (b.asks[0].price - b.bids[0].price) / (b.asks[0].price + b.bids[0].price) * 2e4
        for b in books
    )
