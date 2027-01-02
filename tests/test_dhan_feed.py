from datetime import UTC, datetime
from threading import Lock

import pytest

from akhand_arth.dhan_feed import (
    DHAN_QUOTE_URL,
    DhanFeedError,
    DhanInstrumentRef,
    DhanRestQuoteFeed,
)
from akhand_arth.feeds import FeedRouter
from akhand_arth.market_data import Venue

NOW = datetime(2026, 12, 20, 9, 15, tzinfo=UTC)


class FakeTransport:
    def __init__(self, response=None):
        self.response = response or {
            "status": "success",
            "data": {
                "NSE_FNO": {
                    "49081": {
                        "last_price": 368.15,
                        "depth": {
                            "buy": [
                                {"price": 368.10, "quantity": 1800},
                                {"price": 368.05, "quantity": 25},
                                {"price": 0, "quantity": 0},
                            ],
                            "sell": [
                                {"price": 368.20, "quantity": 1200},
                                {"price": 368.25, "quantity": 40},
                                {"price": 0, "quantity": 0},
                            ],
                        },
                    }
                }
            },
        }
        self.calls = []
        self.lock = Lock()

    def post(self, url, *, headers, payload, timeout_seconds):
        with self.lock:
            self.calls.append((url, dict(headers), dict(payload), timeout_seconds))
        return self.response


def feed(*, entitled=True, transport=None):
    return DhanRestQuoteFeed(
        client_id="client-test",
        access_token="secret-test-token",
        instruments={
            "NIFTY-DEC-FUT": DhanInstrumentRef(
                security_id="49081",
                exchange_segment="NSE_FNO",
                venue=Venue.NSE,
            )
        },
        entitlement_verified=entitled,
        transport=transport or FakeTransport(),
        clock=lambda: NOW.timestamp(),
    )


def test_dhan_rest_snapshot_normalizes_depth_and_is_read_only():
    transport = FakeTransport()
    source = feed(transport=transport)
    events = list(source.events("NIFTY-DEC-FUT", NOW))
    assert len(events) == 1
    event = events[0]
    assert event.metadata.instrument_id == "NIFTY-DEC-FUT"
    assert event.metadata.venue is Venue.NSE
    assert event.metadata.source_id == "dhanhq-rest-quote"
    assert event.metadata.provenance == "vendor"
    assert event.metadata.entitled is True
    assert [level.price for level in event.bids] == [368.10, 368.05]
    assert [level.price for level in event.asks] == [368.20, 368.25]
    assert transport.calls[0][0] == DHAN_QUOTE_URL
    assert transport.calls[0][2] == {"NSE_FNO": [49081]}
    assert transport.calls[0][1]["access-token"] == "secret-test-token"
    assert not any("order" in name for name in dir(source) if not name.startswith("_"))


def test_entitlement_is_never_assumed_from_a_valid_token():
    transport = FakeTransport()
    source = feed(entitled=False, transport=transport)
    events = list(source.events("NIFTY-DEC-FUT", NOW))
    assert events[0].metadata.entitled is False
    router = FeedRouter({Venue.NSE: source})
    _, quality = router.snapshot(Venue.NSE, "NIFTY-DEC-FUT", NOW, NOW)
    assert not quality.eligible
    assert "data entitlement not verified" in quality.reasons


def test_unknown_instrument_fails_closed():
    with pytest.raises(DhanFeedError, match="not mapped"):
        list(feed().events("UNKNOWN", NOW))


def test_unsuccessful_api_status_fails_closed():
    source = feed(transport=FakeTransport({"status": "failure", "data": {}}))
    with pytest.raises(DhanFeedError, match="successful"):
        list(source.events("NIFTY-DEC-FUT", NOW))


def test_missing_or_one_sided_depth_fails_closed():
    source = feed(transport=FakeTransport({
        "status": "success",
        "data": {"NSE_FNO": {"49081": {"depth": {"buy": [], "sell": []}}}},
    }))
    with pytest.raises(DhanFeedError, match="one-sided"):
        list(source.events("NIFTY-DEC-FUT", NOW))


def test_invalid_segment_or_venue_mapping_is_rejected():
    with pytest.raises(ValueError, match="unsupported or mismatched"):
        DhanInstrumentRef("49081", "MCX_COMM", Venue.NSE)



def test_dhan_feed_rejects_naive_since_timestamp():
    with pytest.raises(DhanFeedError, match="timezone-aware"):
        list(feed().events("NIFTY-DEC-FUT", datetime(2026, 12, 20, 9, 15)))



def test_dhan_feed_filters_snapshot_without_consuming_local_sequence():
    from datetime import timedelta

    source = feed()
    assert list(source.events("NIFTY-DEC-FUT", NOW + timedelta(seconds=1))) == []
    accepted = list(source.events("NIFTY-DEC-FUT", NOW))
    assert len(accepted) == 1
    # This ordinal is local to accepted REST snapshots, not a provider sequence.
    assert accepted[0].metadata.sequence_id == 1


def test_dhan_feed_sequence_increments_per_instrument():
    source = feed()
    first = list(source.events("NIFTY-DEC-FUT", NOW))[0]
    second = list(source.events("NIFTY-DEC-FUT", NOW))[0]
    assert first.metadata.sequence_id == 1
    assert second.metadata.sequence_id == 2


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "not-a-list",
        [],
    ],
)
def test_depth_levels_return_empty_for_non_list_payloads(raw):
    assert DhanRestQuoteFeed._levels(raw) == []


def test_depth_levels_reject_non_object_entries():
    with pytest.raises(DhanFeedError, match="malformed depth level"):
        DhanRestQuoteFeed._levels([None])


@pytest.mark.parametrize("item", [{"price": "bad", "quantity": 1}, {"price": 1, "quantity": None}])
def test_depth_levels_reject_non_numeric_values(item):
    with pytest.raises(DhanFeedError, match="invalid depth values"):
        DhanRestQuoteFeed._levels([item])


@pytest.mark.parametrize(
    "item",
    [
        {"price": True, "quantity": 1},
        {"price": 1, "quantity": False},
        {"price": float("inf"), "quantity": 1},
        {"price": 1, "quantity": float("inf")},
        {"price": float("nan"), "quantity": 1},
        {"price": 1, "quantity": float("nan")},
    ],
)
def test_depth_levels_reject_boolean_and_non_finite_values(item):
    with pytest.raises(DhanFeedError, match="invalid depth values"):
        DhanRestQuoteFeed._levels([item])


def test_depth_levels_preserve_valid_values_and_skip_zero_prices():
    levels = DhanRestQuoteFeed._levels(
        [{"price": 0, "quantity": 0}, {"price": "12.5", "quantity": "4"}]
    )
    assert [(level.price, level.quantity) for level in levels] == [(12.5, 4.0)]


def test_dhan_feed_rejects_response_without_requested_instrument():
    source = feed(transport=FakeTransport({"status": "success", "data": {"NSE_FNO": {}}}))
    with pytest.raises(DhanFeedError, match="requested instrument"):
        list(source.events("NIFTY-DEC-FUT", NOW))


def test_dhan_feed_rejects_missing_depth_object():
    source = feed(
        transport=FakeTransport(
            {"status": "success", "data": {"NSE_FNO": {"49081": {"last_price": 100}}}}
        )
    )
    with pytest.raises(DhanFeedError, match="market depth"):
        list(source.events("NIFTY-DEC-FUT", NOW))


def test_dhan_instrument_security_id_must_be_numeric():
    with pytest.raises(ValueError, match="digits only"):
        DhanInstrumentRef("49081x", "NSE_FNO", Venue.NSE)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_request_interval_seconds": 0.99},
        {"timeout_seconds": 0},
        {"timeout_seconds": 31},
        {"instruments": {}},
    ],
)
def test_dhan_feed_rejects_unsafe_configuration(kwargs):
    params = {
        "client_id": "client-test",
        "access_token": "secret-test-token",
        "instruments": {
            "NIFTY-DEC-FUT": DhanInstrumentRef("49081", "NSE_FNO", Venue.NSE)
        },
        "transport": FakeTransport(),
        "clock": lambda: NOW.timestamp(),
    }
    params.update(kwargs)
    with pytest.raises(ValueError):
        DhanRestQuoteFeed(**params)


def test_mcx_commodity_segment_maps_and_routes_depth_snapshot():
    response = {
        "status": "success",
        "data": {
            "MCX_COMM": {
                "123456": {
                    "depth": {
                        "buy": [{"price": 7200, "quantity": 10}],
                        "sell": [{"price": 7201, "quantity": 12}],
                    }
                }
            }
        },
    }
    transport = FakeTransport(response)
    source = DhanRestQuoteFeed(
        client_id="client-test",
        access_token="secret-test-token",
        instruments={
            "CRUDEOIL-NEAR-MONTH": DhanInstrumentRef(
                security_id="123456",
                exchange_segment="MCX_COMM",
                venue=Venue.MCX,
            )
        },
        entitlement_verified=True,
        transport=transport,
        clock=lambda: NOW.timestamp(),
    )
    events = list(source.events("CRUDEOIL-NEAR-MONTH", NOW))
    assert len(events) == 1
    assert events[0].metadata.venue is Venue.MCX
    assert events[0].metadata.instrument_id == "CRUDEOIL-NEAR-MONTH"
    assert transport.calls[0][2] == {"MCX_COMM": [123456]}


@pytest.mark.parametrize("interval", [float("nan"), float("inf"), float("-inf")])
def test_dhan_feed_rejects_non_finite_request_interval(interval):
    with pytest.raises(ValueError, match="at least 1 second"):
        DhanRestQuoteFeed(
            client_id="client-test",
            access_token="secret-test-token",
            instruments={
                "NIFTY-DEC-FUT": DhanInstrumentRef(
                    security_id="49081",
                    exchange_segment="NSE_FNO",
                    venue=Venue.NSE,
                )
            },
            transport=FakeTransport(),
            min_request_interval_seconds=interval,
        )


@pytest.mark.parametrize(
    "timeout_seconds",
    [True, float("nan"), float("inf"), float("-inf"), 0, 31, "10"],
)
def test_dhan_feed_rejects_invalid_timeout_seconds(timeout_seconds):
    with pytest.raises(ValueError, match="finite number"):
        DhanRestQuoteFeed(
            client_id="client-test",
            access_token="secret-test-token",
            instruments={
                "NIFTY-DEC-FUT": DhanInstrumentRef(
                    security_id="49081",
                    exchange_segment="NSE_FNO",
                    venue=Venue.NSE,
                )
            },
            transport=FakeTransport(),
            timeout_seconds=timeout_seconds,
        )


@pytest.mark.parametrize(
    "clock_value",
    [True, float("nan"), float("inf"), float("-inf"), "invalid", 1e300],
)
def test_dhan_feed_rejects_invalid_local_receive_clock(clock_value):
    source = feed()
    source._clock = lambda: clock_value

    with pytest.raises(DhanFeedError, match="local receive clock"):
        list(source.events("NIFTY-DEC-FUT", NOW))
