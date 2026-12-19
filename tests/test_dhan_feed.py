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
