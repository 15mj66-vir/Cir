from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from akhand_arth.dhan_feed import DhanFeedError
from akhand_arth.dhan_historical import (
    DHAN_HISTORICAL_URL,
    DHAN_INTRADAY_URL,
    DhanHistoricalDataFeed,
    DhanHistoricalInstrument,
)
from akhand_arth.market_data import Venue

IST = ZoneInfo("Asia/Kolkata")
def epoch(value):
    return int(value.astimezone(UTC).timestamp())


def payload():
    return {
        "status": "success",
        "data": {
            "open": [100, 101],
            "high": [102, 103],
            "low": [99, 100],
            "close": [101, 102],
            "volume": [1000, 1200],
            "timestamp": [
                epoch(datetime(2026, 12, 26, 9, 15, tzinfo=IST)),
                epoch(datetime(2026, 12, 26, 9, 16, tzinfo=IST)),
            ],
            "open_interest": [5000, 5100],
        },
    }


class FakeTransport:
    def __init__(self, response=None):
        self.response = response if response is not None else payload()
        self.calls = []

    def post(self, url, *, headers, payload, timeout_seconds):
        self.calls.append((url, dict(headers), dict(payload), timeout_seconds))
        return self.response


def feed(*, transport=None, entitled=False):
    return DhanHistoricalDataFeed(
        client_id="client-test",
        access_token="secret-test-token",
        instruments={
            "NIFTY-FUT": DhanHistoricalInstrument(
                security_id="49081",
                exchange_segment="NSE_FNO",
                instrument_type="FUTIDX",
                venue=Venue.NSE,
            )
        },
        entitlement_verified=entitled,
        transport=transport or FakeTransport(),
    )


def test_daily_fetch_normalizes_candles_and_preserves_oi():
    transport = FakeTransport()
    source = feed(transport=transport, entitled=True)

    batch = source.daily(
        "NIFTY-FUT",
        date(2026, 12, 26),
        date(2026, 12, 26),
        include_oi=True,
    )

    assert len(batch.candles) == 2
    assert batch.candles[0].bar.time == datetime(2026, 12, 26, 9, 15, tzinfo=IST)
    assert batch.candles[1].bar.close == 102
    assert batch.candles[1].open_interest == 5100
    assert batch.entitlement_verified is True
    assert batch.interval_minutes is None
    assert transport.calls[0][0] == DHAN_HISTORICAL_URL
    assert transport.calls[0][2] == {
        "securityId": "49081",
        "exchangeSegment": "NSE_FNO",
        "instrument": "FUTIDX",
        "expiryCode": 0,
        "oi": True,
        "fromDate": "2026-12-26",
        "toDate": "2026-12-26",
    }


def test_daily_response_accepts_legacy_start_time_field():
    response = payload()
    response["data"]["start_Time"] = response["data"].pop("timestamp")

    batch = feed(transport=FakeTransport(response)).daily(
        "NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26)
    )

    assert len(batch.candles) == 2


def test_intraday_request_uses_ist_range_and_supported_interval():
    transport = FakeTransport()
    batch = feed(transport=transport).intraday(
        "NIFTY-FUT",
        datetime(2026, 12, 26, 3, 45, tzinfo=ZoneInfo("UTC")),
        datetime(2026, 12, 26, 4, 0, tzinfo=ZoneInfo("UTC")),
        interval_minutes=5,
    )

    assert batch.interval_minutes == 5
    assert transport.calls[0][0] == DHAN_INTRADAY_URL
    assert transport.calls[0][2]["fromDate"] == "2026-12-26 09:15:00"
    assert transport.calls[0][2]["toDate"] == "2026-12-26 09:30:00"


def test_default_entitlement_is_not_assumed_from_credentials():
    batch = feed().daily("NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26))

    assert batch.entitlement_verified is False


def test_unknown_instrument_fails_closed():
    with pytest.raises(DhanFeedError, match="not mapped"):
        feed().daily("UNKNOWN", date(2026, 12, 26), date(2026, 12, 26))


@pytest.mark.parametrize(
    "from_date,to_date",
    [
        (date(2026, 12, 27), date(2026, 12, 26)),
        (datetime(2026, 12, 26), date(2026, 12, 26)),
    ],
)
def test_invalid_daily_date_range_is_rejected(from_date, to_date):
    with pytest.raises(ValueError):
        feed().daily("NIFTY-FUT", from_date, to_date)


@pytest.mark.parametrize(
    "from_time,to_time,interval",
    [
        (datetime(2026, 12, 26, 9, 15), datetime(2026, 12, 26, 9, 30), 1),
        (
            datetime(2026, 12, 26, 9, 30, tzinfo=IST),
            datetime(2026, 12, 26, 9, 15, tzinfo=IST),
            1,
        ),
        (
            datetime(2026, 12, 26, 9, 15, tzinfo=IST),
            datetime(2026, 12, 26, 9, 30, tzinfo=IST),
            2,
        ),
    ],
)
def test_invalid_intraday_range_or_interval_is_rejected(from_time, to_time, interval):
    with pytest.raises(ValueError):
        feed().intraday(
            "NIFTY-FUT", from_time, to_time, interval_minutes=interval
        )


def test_rejects_non_success_provider_status():
    transport = FakeTransport({"status": "failure", "data": {}})
    with pytest.raises(DhanFeedError, match="successful"):
        feed(transport=transport).daily(
            "NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26)
        )


@pytest.mark.parametrize(
    "change,expected",
    [
        (lambda data: data.pop("close"), "missing close"),
        (lambda data: data["volume"].pop(), "inconsistent lengths"),
        (lambda data: data["timestamp"].pop(), "inconsistent lengths"),
        (lambda data: data["open_interest"].pop(), "inconsistent lengths"),
    ],
)
def test_rejects_missing_or_misaligned_response_arrays(change, expected):
    response = payload()
    change(response["data"])

    with pytest.raises(DhanFeedError, match=expected):
        feed(transport=FakeTransport(response)).daily(
            "NIFTY-FUT",
            date(2026, 12, 26),
            date(2026, 12, 26),
            include_oi=expected == "inconsistent lengths",
        )


def test_rejects_missing_oi_when_requested():
    response = payload()
    response["data"].pop("open_interest")

    with pytest.raises(DhanFeedError, match="missing open_interest"):
        feed(transport=FakeTransport(response)).daily(
            "NIFTY-FUT",
            date(2026, 12, 26),
            date(2026, 12, 26),
            include_oi=True,
        )


def test_rejects_out_of_order_or_duplicate_candles():
    response = payload()
    response["data"]["timestamp"].reverse()

    with pytest.raises(DhanFeedError, match="strictly chronological"):
        feed(transport=FakeTransport(response)).daily(
            "NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26)
        )


def test_rejects_incoherent_ohlc_values():
    response = payload()
    response["data"]["high"][0] = 99

    with pytest.raises(DhanFeedError, match="invalid candle"):
        feed(transport=FakeTransport(response)).daily(
            "NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26)
        )


def test_rejects_invalid_instrument_mapping():
    with pytest.raises(ValueError, match="unsupported or mismatched"):
        DhanHistoricalInstrument(
            security_id="49081",
            exchange_segment="MCX_COMM",
            instrument_type="FUTCOM",
            venue=Venue.NSE,
        )


def test_rejects_invalid_oi_values():
    response = payload()
    response["data"]["open_interest"][0] = -1

    with pytest.raises(DhanFeedError, match="invalid candle"):
        feed(transport=FakeTransport(response)).daily(
            "NIFTY-FUT",
            date(2026, 12, 26),
            date(2026, 12, 26),
            include_oi=True,
        )


def test_transport_errors_are_sanitized():
    class BrokenTransport:
        def post(self, *args, **kwargs):
            raise RuntimeError("sensitive transport details")

    with pytest.raises(DhanFeedError, match="transport failed") as exc:
        feed(transport=BrokenTransport()).daily(
            "NIFTY-FUT", date(2026, 12, 26), date(2026, 12, 26)
        )
    assert "sensitive transport details" not in str(exc.value)


def test_historical_feed_repr_does_not_leak_credentials():
    text = repr(feed())

    assert "secret-test-token" not in text
    assert "client-test" not in text


def test_rejects_candles_outside_requested_intraday_range():
    response = payload()
    response["data"]["timestamp"][0] = epoch(
        datetime(2026, 12, 26, 9, 14, tzinfo=IST)
    )

    with pytest.raises(DhanFeedError, match="outside the requested range"):
        feed(transport=FakeTransport(response)).intraday(
            "NIFTY-FUT",
            datetime(2026, 12, 26, 9, 15, tzinfo=IST),
            datetime(2026, 12, 26, 9, 30, tzinfo=IST),
            interval_minutes=1,
        )
