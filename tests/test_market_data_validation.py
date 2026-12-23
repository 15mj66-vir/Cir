from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.india_market_costs import InstrumentSpec
from akhand_arth.market_data_validation import (
    MarketDataValidationError,
    MarketQuote,
    validate_market_quote,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def spec():
    return InstrumentSpec(
        instrument_id="NSE:NIFTY-DEC",
        exchange="NSE",
        segment="EQUITY_FUTURES",
        symbol="NIFTY-DEC",
        currency="INR",
        lot_size=25,
        contract_multiplier=1,
        tick_size=0.05,
        effective_from=NOW.date(),
        source="test-master",
        verified_at=NOW,
    )


def quote(**overrides):
    values = dict(
        instrument_id="NSE:NIFTY-DEC",
        exchange="NSE",
        symbol="NIFTY-DEC",
        bid=24999.95,
        ask=25000.05,
        last=25000.0,
        observed_at=NOW,
        received_at=NOW,
        source="test-feed",
        sequence=10,
    )
    values.update(overrides)
    return MarketQuote(**values)


def test_valid_quote_returns_age_spread_and_mid():
    result = validate_market_quote(quote(), spec(), as_of=NOW)
    assert result.age == timedelta(0)
    assert result.spread == pytest.approx(0.1)
    assert result.mid == pytest.approx(25000)


def test_stale_future_and_naive_timestamps_rejected():
    with pytest.raises(MarketDataValidationError, match="stale"):
        validate_market_quote(
            quote(observed_at=NOW - timedelta(seconds=10)),
            spec(),
            as_of=NOW,
        )
    with pytest.raises(MarketDataValidationError, match="future"):
        validate_market_quote(
            quote(observed_at=NOW + timedelta(seconds=3), received_at=NOW + timedelta(seconds=3)),
            spec(),
            as_of=NOW,
        )
    with pytest.raises(MarketDataValidationError, match="timezone"):
        validate_market_quote(
            quote(observed_at=datetime(2026, 12, 20, 12, 0)),
            spec(),
            as_of=NOW,
        )


def test_identity_book_and_tick_validation_fail_closed():
    with pytest.raises(MarketDataValidationError, match="mismatch"):
        validate_market_quote(quote(symbol="WRONG"), spec(), as_of=NOW)
    with pytest.raises(MarketDataValidationError, match="crossed"):
        validate_market_quote(quote(bid=25001, ask=25000), spec(), as_of=NOW)
    with pytest.raises(MarketDataValidationError, match="tick size"):
        validate_market_quote(quote(last=25000.03), spec(), as_of=NOW)
    with pytest.raises(MarketDataValidationError, match="positive"):
        validate_market_quote(quote(last=float("nan")), spec(), as_of=NOW)


def test_receive_timestamp_must_not_precede_observation():
    with pytest.raises(MarketDataValidationError, match="precedes"):
        validate_market_quote(
            quote(received_at=NOW - timedelta(seconds=1)),
            spec(),
            as_of=NOW,
        )
