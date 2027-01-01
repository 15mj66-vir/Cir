from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.market_data import (
    DepthLevel,
    DepthSnapshot,
    EventMetadata,
    QuoteEvent,
    TradeEvent,
    Venue,
)
from akhand_arth.microstructure_metrics import (
    depth_imbalance,
    quoted_spread,
    realized_volatility_proxy,
    relative_quoted_spread,
    trade_intensity,
)

NOW = datetime(2026, 12, 19, 9, 15, tzinfo=UTC)


def meta(sequence: int, seconds: int = 0, instrument: str = "NIFTY") -> EventMetadata:
    event_time = NOW + timedelta(seconds=seconds)
    return EventMetadata(
        instrument_id=instrument,
        venue=Venue.SIMULATED,
        source_id="synthetic-fixture",
        sequence_id=sequence,
        event_time=event_time,
        received_at=event_time + timedelta(milliseconds=1),
        provenance="synthetic",
    )


def test_quoted_spread_metrics():
    quote = QuoteEvent(
        metadata=meta(1), bid_price=99, bid_quantity=10, ask_price=101, ask_quantity=12
    )
    assert quoted_spread(quote) == 2
    assert relative_quoted_spread(quote) == pytest.approx(2 / 100)


def test_depth_imbalance_top_levels_and_empty_book():
    book = DepthSnapshot(
        metadata=meta(1),
        bids=[DepthLevel(price=100, quantity=30), DepthLevel(price=99, quantity=10)],
        asks=[DepthLevel(price=101, quantity=10), DepthLevel(price=102, quantity=10)],
    )
    assert depth_imbalance(book) == pytest.approx(0.5)
    assert depth_imbalance(book, levels=None) == pytest.approx(1 / 3)
    assert depth_imbalance(DepthSnapshot(metadata=meta(2))) is None
    with pytest.raises(ValueError):
        depth_imbalance(book, levels=0)


def test_trade_intensity_requires_positive_window():
    trades = [TradeEvent(metadata=meta(1), price=100, quantity=1)]
    assert trade_intensity(trades, 2) == 0.5
    with pytest.raises(ValueError):
        trade_intensity(trades, 0)


def test_realized_volatility_proxy_is_non_annualized_and_time_ordered():
    from math import log

    trades = [
        TradeEvent(metadata=meta(2, 1), price=110, quantity=1),
        TradeEvent(metadata=meta(1, 0), price=100, quantity=1),
    ]
    assert realized_volatility_proxy(trades) == pytest.approx(abs(log(1.1)))
    assert realized_volatility_proxy(trades[:1]) is None


def test_realized_volatility_rejects_mixed_instruments():
    trades = [
        TradeEvent(metadata=meta(1, 0, "NIFTY"), price=100, quantity=1),
        TradeEvent(metadata=meta(2, 1, "BANKNIFTY"), price=101, quantity=1),
    ]
    with pytest.raises(ValueError):
        realized_volatility_proxy(trades)


def test_realized_volatility_rejects_mixed_venues():
    other_metadata = meta(2, 1).model_copy(update={"venue": Venue.NSE})
    trades = [
        TradeEvent(metadata=meta(1, 0), price=100, quantity=1),
        TradeEvent(metadata=other_metadata, price=101, quantity=1),
    ]
    with pytest.raises(ValueError, match="one instrument and venue"):
        realized_volatility_proxy(trades)


@pytest.mark.parametrize("levels", [0, -1, True, 1.5, "2"])
def test_depth_imbalance_rejects_non_integer_or_non_positive_levels(levels):
    book = DepthSnapshot(
        metadata=meta(3),
        bids=[DepthLevel(price=100, quantity=10)],
        asks=[DepthLevel(price=101, quantity=10)],
    )
    with pytest.raises(ValueError, match="positive integer or None"):
        depth_imbalance(book, levels=levels)


@pytest.mark.parametrize("window", [0, -1, True, float("nan"), float("inf"), "5"])
def test_trade_intensity_rejects_non_finite_or_invalid_window(window):
    with pytest.raises(ValueError, match="finite and positive"):
        trade_intensity([], window)
