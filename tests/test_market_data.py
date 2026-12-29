from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.market_data import (
    DepthLevel,
    DepthSnapshot,
    EventMetadata,
    Instrument,
    QuoteEvent,
    TradeEvent,
    Venue,
)
from akhand_arth.replay import ReplayValidationError, replay_events

NOW = datetime(2026, 12, 19, 9, 15, tzinfo=UTC)


def metadata(sequence_id: int, *, seconds: int = 0) -> EventMetadata:
    event_time = NOW + timedelta(seconds=seconds)
    return EventMetadata(
        instrument_id="NIFTY",
        venue=Venue.NSE,
        source_id="fixture",
        sequence_id=sequence_id,
        event_time=event_time,
        received_at=event_time + timedelta(milliseconds=5),
        provenance="synthetic",
    )


def test_instrument_requires_explicit_identity():
    instrument = Instrument(
        instrument_id="NSE:NIFTY",
        symbol="NIFTY",
        venue=Venue.NSE,
        asset_class="index",
    )
    assert instrument.currency == "INR"


def test_trade_event_accepts_positive_price_and_quantity():
    event = TradeEvent(metadata=metadata(1), price=25000, quantity=50)
    assert event.quantity == 50


@pytest.mark.parametrize("sequence_id", [True, "7", 7.0])
def test_metadata_rejects_non_integer_sequence_ids(sequence_id):
    with pytest.raises(ValidationError):
        metadata(sequence_id)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_trade_event_rejects_non_finite_price_and_quantity(value):
    with pytest.raises(ValidationError):
        TradeEvent(metadata=metadata(1), price=value, quantity=1)
    with pytest.raises(ValidationError):
        TradeEvent(metadata=metadata(1), price=100, quantity=value)


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_quote_event_rejects_non_finite_values(value):
    with pytest.raises(ValidationError):
        QuoteEvent(
            metadata=metadata(1),
            bid_price=value,
            bid_quantity=1,
            ask_price=101,
            ask_quantity=1,
        )


def test_depth_level_rejects_non_finite_values():
    with pytest.raises(ValidationError):
        DepthLevel(price=float("inf"), quantity=1)
    with pytest.raises(ValidationError):
        DepthLevel(price=100, quantity=float("nan"))


def test_quote_rejects_crossed_market():
    with pytest.raises(ValidationError):
        QuoteEvent(
            metadata=metadata(1),
            bid_price=101,
            bid_quantity=10,
            ask_price=100,
            ask_quantity=12,
        )


def test_depth_requires_sorted_levels_and_non_crossed_best_prices():
    with pytest.raises(ValidationError):
        DepthSnapshot(
            metadata=metadata(1),
            bids=[DepthLevel(price=99, quantity=10), DepthLevel(price=100, quantity=5)],
            asks=[DepthLevel(price=101, quantity=10)],
        )


def test_timestamps_must_be_timezone_aware():
    with pytest.raises(ValidationError):
        EventMetadata(
            instrument_id="NIFTY",
            venue=Venue.NSE,
            source_id="fixture",
            sequence_id=1,
            event_time=datetime(2026, 12, 19, 9, 15),
            received_at=NOW,
        )


def test_replay_is_deterministic_and_orders_by_event_time():
    later = TradeEvent(metadata=metadata(2, seconds=2), price=102, quantity=1)
    earlier = TradeEvent(metadata=metadata(1, seconds=1), price=101, quantity=1)
    assert list(replay_events([later, earlier])) == [earlier, later]
    assert list(replay_events([later, earlier])) == list(replay_events([earlier, later]))


def test_replay_rejects_duplicate_source_sequence():
    first = TradeEvent(metadata=metadata(7), price=100, quantity=1)
    duplicate = QuoteEvent(
        metadata=metadata(7, seconds=1),
        bid_price=99,
        bid_quantity=1,
        ask_price=101,
        ask_quantity=1,
    )
    with pytest.raises(ReplayValidationError):
        list(replay_events([first, duplicate]))


def test_signal_eligibility_accepts_fresh_entitled_vendor_event():
    event = metadata(1).model_copy(
        update={"provenance": "vendor", "entitled": True}
    )
    event.assert_signal_eligible(
        now=NOW + timedelta(seconds=1), max_age=timedelta(seconds=2)
    )


@pytest.mark.parametrize(
    ("updates", "now", "max_age", "message"),
    [
        ({"provenance": "vendor", "entitled": False}, NOW, timedelta(seconds=2), "entitlement"),
        ({"provenance": "synthetic", "entitled": True}, NOW, timedelta(seconds=2), "synthetic"),
        (
            {"provenance": "vendor", "entitled": True},
            NOW + timedelta(seconds=10),
            timedelta(seconds=2),
            "stale",
        ),
        (
            {"provenance": "vendor", "entitled": True},
            NOW - timedelta(seconds=1),
            timedelta(seconds=2),
            "future",
        ),
    ],
)
def test_signal_eligibility_rejects_untrusted_or_stale_events(
    updates, now, max_age, message
):
    event = metadata(1).model_copy(update=updates)
    with pytest.raises(ValueError, match=message):
        event.assert_signal_eligible(now=now, max_age=max_age)


@pytest.mark.parametrize("max_age", [None, 1, True])
def test_signal_eligibility_rejects_non_timedelta_freshness_window(max_age):
    event = metadata(1).model_copy(update={"provenance": "vendor", "entitled": True})
    with pytest.raises(ValueError, match="max_age must be a timedelta"):
        event.assert_signal_eligible(now=NOW, max_age=max_age)


def test_signal_eligibility_rejects_naive_now_and_nonpositive_age():
    event = metadata(1).model_copy(update={"provenance": "vendor", "entitled": True})
    with pytest.raises(ValueError, match="timezone-aware"):
        event.assert_signal_eligible(
            now=datetime(2026, 12, 19, 9, 15), max_age=timedelta(seconds=1)
        )
    with pytest.raises(ValueError, match="max_age"):
        event.assert_signal_eligible(now=NOW, max_age=timedelta(0))


@pytest.mark.parametrize("entitled", [1, "true", 0])
def test_metadata_rejects_coerced_entitlement_values(entitled):
    with pytest.raises(ValidationError):
        EventMetadata(
            instrument_id="NIFTY",
            venue=Venue.NSE,
            source_id="fixture",
            sequence_id=1,
            event_time=NOW,
            received_at=NOW,
            provenance="vendor",
            entitled=entitled,
        )


def test_signal_eligibility_rejects_future_receive_time_when_event_time_is_past():
    event = metadata(1).model_copy(
        update={
            "event_time": NOW - timedelta(seconds=1),
            "received_at": NOW + timedelta(milliseconds=1),
            "provenance": "vendor",
            "entitled": True,
        }
    )
    with pytest.raises(ValueError, match="future"):
        event.assert_signal_eligible(now=NOW, max_age=timedelta(seconds=2))


def test_signal_eligibility_accepts_exact_staleness_boundary_and_rejects_older_event():
    event = metadata(1).model_copy(update={"provenance": "vendor", "entitled": True})
    event.assert_signal_eligible(now=NOW + timedelta(seconds=2), max_age=timedelta(seconds=2))
    with pytest.raises(ValueError, match="stale"):
        event.assert_signal_eligible(
            now=NOW + timedelta(seconds=2, microseconds=1),
            max_age=timedelta(seconds=2),
        )
