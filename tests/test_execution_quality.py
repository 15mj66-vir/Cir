from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.execution_quality import (
    ExecutionQualityError,
    ExecutionQualityPolicy,
    ExecutionSide,
    MarketQuoteSnapshot,
    QuoteLevel,
    evaluate_execution_quality,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def quote(*, observed_at=NOW, bids=None, asks=None):
    return MarketQuoteSnapshot(
        instrument_id="NSE:TEST",
        bid_levels=tuple(bids or (QuoteLevel(99.9, 20), QuoteLevel(99.8, 20))),
        ask_levels=tuple(asks or (QuoteLevel(100.0, 20), QuoteLevel(100.1, 20))),
        observed_at=observed_at,
        source="test-feed",
        sequence=12,
    )


def test_execution_quality_accepts_fresh_tight_deep_quote():
    decision = evaluate_execution_quality(
        quote=quote(),
        side=ExecutionSide.BUY,
        requested_quantity=10,
        reference_price=100,
        checked_at=NOW + timedelta(milliseconds=200),
        policy=ExecutionQualityPolicy(max_spread_bps=20, max_slippage_bps=15),
    )
    assert decision.allowed
    assert decision.slippage_bps == 0
    assert decision.quote_sequence == 12


def test_execution_quality_rejects_stale_quote():
    decision = evaluate_execution_quality(
        quote=quote(observed_at=NOW - timedelta(seconds=3)),
        side=ExecutionSide.BUY,
        requested_quantity=1,
        reference_price=100,
        checked_at=NOW,
        policy=ExecutionQualityPolicy(),
    )
    assert not decision.allowed
    assert "quote is stale" in decision.reasons


def test_execution_quality_rejects_insufficient_depth():
    decision = evaluate_execution_quality(
        quote=quote(asks=(QuoteLevel(100, 2),)),
        side=ExecutionSide.BUY,
        requested_quantity=3,
        reference_price=100,
        checked_at=NOW,
        policy=ExecutionQualityPolicy(),
    )
    assert not decision.allowed
    assert "visible order-book depth cannot cover requested quantity" in decision.reasons


def test_execution_quality_rejects_wide_spread_and_excessive_slippage():
    decision = evaluate_execution_quality(
        quote=quote(
            bids=(QuoteLevel(98, 20),),
            asks=(QuoteLevel(102, 20),),
        ),
        side=ExecutionSide.BUY,
        requested_quantity=10,
        reference_price=100,
        checked_at=NOW,
        policy=ExecutionQualityPolicy(max_spread_bps=10, max_slippage_bps=10),
    )
    assert not decision.allowed
    assert "bid-ask spread exceeds policy" in decision.reasons
    assert "visible-book slippage exceeds policy" in decision.reasons


def test_execution_quality_sell_side_uses_bid_book():
    decision = evaluate_execution_quality(
        quote=quote(),
        side=ExecutionSide.SELL,
        requested_quantity=10,
        reference_price=100,
        checked_at=NOW,
        policy=ExecutionQualityPolicy(max_slippage_bps=20),
    )
    assert decision.allowed
    assert decision.reference_price == 99.9


def test_quote_rejects_crossed_book_and_naive_timestamp():
    with pytest.raises(ExecutionQualityError, match="crossed"):
        quote(bids=(QuoteLevel(101, 10),), asks=(QuoteLevel(100, 10),))
    with pytest.raises(ExecutionQualityError, match="timezone-aware"):
        quote(observed_at=datetime(2026, 12, 20, 12, 0))
