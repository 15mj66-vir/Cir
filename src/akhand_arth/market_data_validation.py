"""Market quote provenance, freshness and instrument-consistency validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from akhand_arth.india_market_costs import InstrumentSpec


class MarketDataValidationError(ValueError):
    "Raised when a quote is not safe to use for decision support."


@dataclass(frozen=True)
class MarketQuote:
    instrument_id: str
    exchange: str
    symbol: str
    bid: float
    ask: float
    last: float
    observed_at: datetime
    received_at: datetime
    source: str
    sequence: int | None = None


@dataclass(frozen=True)
class ValidatedQuote:
    quote: MarketQuote
    age: timedelta
    spread: float
    mid: float


def validate_market_quote(
    quote: MarketQuote,
    instrument: InstrumentSpec,
    *,
    as_of: datetime,
    max_age: timedelta = timedelta(seconds=5),
    max_future_skew: timedelta = timedelta(seconds=1),
) -> ValidatedQuote:
    """Fail closed on mismatched identity, invalid book, stale/future timestamps or prices."""
    for label, timestamp in (
        ("as_of", as_of),
        ("observed_at", quote.observed_at),
        ("received_at", quote.received_at),
    ):
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise MarketDataValidationError(f"{label} must be timezone-aware")
    if max_age.total_seconds() <= 0 or max_future_skew.total_seconds() < 0:
        raise MarketDataValidationError("invalid freshness limits")
    if quote.observed_at > as_of + max_future_skew:
        raise MarketDataValidationError("quote timestamp is too far in the future")
    if quote.received_at > as_of + max_future_skew:
        raise MarketDataValidationError("receive timestamp is too far in the future")
    if quote.received_at < quote.observed_at:
        raise MarketDataValidationError("receive timestamp precedes quote observation")
    age = as_of - quote.observed_at
    if age > max_age:
        raise MarketDataValidationError("stale market quote")
    if quote.instrument_id != instrument.instrument_id:
        raise MarketDataValidationError("instrument_id mismatch")
    if quote.exchange.upper() != instrument.exchange.upper() or quote.symbol != instrument.symbol:
        raise MarketDataValidationError("exchange or symbol mismatch")
    if not quote.source.strip():
        raise MarketDataValidationError("quote source is required")
    if quote.sequence is not None and quote.sequence < 0:
        raise MarketDataValidationError("sequence must be non-negative")
    prices = (quote.bid, quote.ask, quote.last)
    if not all(math.isfinite(price) and price > 0 for price in prices):
        raise MarketDataValidationError("bid, ask and last must be positive and finite")
    if quote.bid > quote.ask:
        raise MarketDataValidationError("crossed quote: bid exceeds ask")
    tick_ratio = quote.last / instrument.tick_size
    if not math.isclose(tick_ratio, round(tick_ratio), rel_tol=0.0, abs_tol=1e-8):
        raise MarketDataValidationError("last price is not aligned to instrument tick size")
    return ValidatedQuote(
        quote=quote,
        age=age,
        spread=quote.ask - quote.bid,
        mid=(quote.ask + quote.bid) / 2.0,
    )
