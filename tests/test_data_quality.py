from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.data_quality import check_events
from akhand_arth.market_data import (
    DepthLevel,
    DepthSnapshot,
    EventMetadata,
    TradeEvent,
    Venue,
)

NOW = datetime(2026, 12, 26, 9, 15, tzinfo=UTC)


def metadata(
    sequence: int = 1,
    *,
    seconds_ago: int = 0,
    source: str = "feed-a",
    entitled: bool = True,
    provenance: str = "vendor",
    instrument: str = "NIFTY",
    venue: Venue = Venue.NSE,
) -> EventMetadata:
    event_time = NOW - timedelta(seconds=seconds_ago)
    return EventMetadata(
        instrument_id=instrument,
        venue=venue,
        source_id=source,
        sequence_id=sequence,
        event_time=event_time,
        received_at=event_time + timedelta(milliseconds=10),
        provenance=provenance,
        entitled=entitled,
    )


def trade(sequence: int = 1, **kwargs) -> TradeEvent:
    return TradeEvent(metadata=metadata(sequence, **kwargs), price=25000, quantity=50)


def test_clean_entitled_vendor_event_is_eligible():
    report = check_events([trade()], NOW, timedelta(seconds=5))

    assert report.eligible
    assert report.reasons == []


def test_empty_event_window_is_ineligible():
    report = check_events([], NOW, timedelta(seconds=5))

    assert not report.eligible
    assert report.reasons == ["no market data"]


def test_unentitled_or_unapproved_origin_is_ineligible():
    report = check_events(
        [trade(entitled=False, provenance="synthetic")],
        NOW,
        timedelta(seconds=5),
    )

    assert not report.eligible
    assert "data entitlement not verified" in report.reasons
    assert "origin not allowed: synthetic" in report.reasons


def test_sequence_gap_and_duplicate_are_detected_in_receive_order():
    report = check_events(
        [trade(10), trade(12), trade(12)],
        NOW,
        timedelta(seconds=5),
    )

    assert "sequence gap" in report.reasons
    assert "duplicate or out-of-order sequence" in report.reasons


def test_sequence_streams_are_isolated_by_source():
    report = check_events(
        [trade(10), trade(1, source="feed-b")],
        NOW,
        timedelta(seconds=5),
    )

    assert report.eligible


def test_staleness_uses_newest_event_per_stream():
    report = check_events(
        [trade(1, seconds_ago=30), trade(2, seconds_ago=2)],
        NOW,
        timedelta(seconds=5),
    )

    assert report.eligible


def test_stale_stream_is_rejected():
    report = check_events(
        [trade(1, seconds_ago=30)],
        NOW,
        timedelta(seconds=5),
    )

    assert report.reasons == ["stale data"]


def test_future_timestamp_beyond_tolerance_is_rejected():
    future = NOW + timedelta(seconds=3)
    event = TradeEvent(
        metadata=EventMetadata(
            instrument_id="NIFTY",
            venue=Venue.NSE,
            source_id="feed-a",
            sequence_id=1,
            event_time=future,
            received_at=future + timedelta(milliseconds=10),
            provenance="vendor",
            entitled=True,
        ),
        price=25000,
        quantity=50,
    )

    report = check_events([event], NOW, timedelta(seconds=5))

    assert "event is dated in the future" in report.reasons


def test_future_timestamp_inside_clock_tolerance_is_allowed():
    future = NOW + timedelta(milliseconds=500)
    event = TradeEvent(
        metadata=EventMetadata(
            instrument_id="NIFTY",
            venue=Venue.NSE,
            source_id="feed-a",
            sequence_id=1,
            event_time=future,
            received_at=future + timedelta(milliseconds=10),
            provenance="vendor",
            entitled=True,
        ),
        price=25000,
        quantity=50,
    )

    assert check_events(
        [event], NOW, timedelta(seconds=5), clock_tolerance=timedelta(seconds=1)
    ).eligible


@pytest.mark.parametrize(
    "bids,asks,expected",
    [
        ([DepthLevel(price=100, quantity=10)], [DepthLevel(price=101, quantity=10)], None),
        ([], [DepthLevel(price=101, quantity=10)], "one-sided book"),
        (
            [DepthLevel(price=101, quantity=10)],
            [DepthLevel(price=101, quantity=10)],
            "crossed or locked book",
        ),
    ],
)
def test_depth_book_quality_gate(bids, asks, expected):
    event = DepthSnapshot(metadata=metadata(), bids=bids, asks=asks)

    report = check_events([event], NOW, timedelta(seconds=5))

    if expected is None:
        assert report.eligible
    else:
        assert expected in report.reasons


@pytest.mark.parametrize(
    "now,max_age,tolerance,message",
    [
        (
            datetime(2026, 12, 26, 9, 15),
            timedelta(seconds=5),
            timedelta(seconds=1),
            "timezone-aware",
        ),
        (NOW, timedelta(0), timedelta(seconds=1), "max_age must be positive"),
        (NOW, timedelta(seconds=5), timedelta(seconds=-1), "cannot be negative"),
    ],
)
def test_invalid_quality_gate_configuration_is_rejected(
    now, max_age, tolerance, message
):
    with pytest.raises(ValueError, match=message):
        check_events(
            [trade()],
            now,
            max_age,
            clock_tolerance=tolerance,
        )



def test_sequence_streams_are_isolated_by_venue_and_instrument():
    report = check_events(
        [
            trade(10, instrument="NIFTY", venue=Venue.NSE),
            trade(1, instrument="BANKNIFTY", venue=Venue.NSE),
            trade(1, instrument="NIFTY", venue=Venue.BSE),
        ],
        NOW,
        timedelta(seconds=5),
    )

    assert report.eligible
    assert report.reasons == []
