"""Simple descriptive microstructure metrics over supplied events."""
from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise
from math import isfinite, log, sqrt

from akhand_arth.market_data import DepthSnapshot, QuoteEvent, TradeEvent


def quoted_spread(quote: QuoteEvent) -> float:
    """Return the absolute best-quote spread in price units."""
    return quote.ask_price - quote.bid_price


def relative_quoted_spread(quote: QuoteEvent) -> float:
    """Return spread divided by quote midpoint."""
    midpoint = (quote.ask_price + quote.bid_price) / 2
    return quoted_spread(quote) / midpoint


def depth_imbalance(snapshot: DepthSnapshot, levels: int | None = 1) -> float | None:
    """Return (bid depth - ask depth) / total depth for top N levels."""
    if levels is not None and (
        isinstance(levels, bool) or not isinstance(levels, int) or levels < 1
    ):
        raise ValueError("levels must be a positive integer or None")
    bids = snapshot.bids if levels is None else snapshot.bids[:levels]
    asks = snapshot.asks if levels is None else snapshot.asks[:levels]
    bid_qty = sum(level.quantity for level in bids)
    ask_qty = sum(level.quantity for level in asks)
    total = bid_qty + ask_qty
    if total == 0:
        return None
    return (bid_qty - ask_qty) / total


def trade_intensity(trades: Sequence[TradeEvent], window_seconds: float) -> float:
    """Return observed trade count per second for a supplied window."""
    if (
        isinstance(window_seconds, bool)
        or not isinstance(window_seconds, (int, float))
        or not isfinite(window_seconds)
        or window_seconds <= 0
    ):
        raise ValueError("window_seconds must be finite and positive")
    return len(trades) / window_seconds


def realized_volatility_proxy(trades: Sequence[TradeEvent]) -> float | None:
    """Return non-annualized root-sum-square log returns for one instrument/venue."""
    if len(trades) < 2:
        return None
    identities = {
        (trade.metadata.instrument_id, trade.metadata.venue) for trade in trades
    }
    if len(identities) != 1:
        raise ValueError("trades must belong to one instrument and venue")
    ordered = sorted(trades, key=lambda trade: trade.metadata.event_time)
    returns = [
        log(current.price / previous.price)
        for previous, current in pairwise(ordered)
    ]
    return sqrt(sum(value * value for value in returns))
