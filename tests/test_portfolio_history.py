from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from akhand_arth.portfolio.data import DailyBar, load_daily_csv
from akhand_arth.portfolio.dhan_history import (
    DHAN_HISTORICAL_URL,
    DhanHistoricalDailyClient,
    DhanHistoricalError,
    DhanHistoricalInstrument,
    DhanHistoricalInstrumentRegistry,
    HistoricalCandle,
    UrllibDhanHistoricalTransport,
)
from akhand_arth.portfolio.validation import (
    DailyDataValidator,
    load_exchange_sessions_csv,
)

IST = ZoneInfo("Asia/Kolkata")


class FakeHistoricalTransport:
    def __init__(self, response=None):
        self.response = response or {
            "status": "success",
            "data": {
                "open": [100.0, 102.0],
                "high": [105.0, 106.0],
                "low": [99.0, 101.0],
                "close": [103.0, 104.0],
                "volume": [1000, 1200],
                "timestamp": [
                    int(datetime(2025, 1, 2, 0, 0, tzinfo=IST).timestamp()),
                    int(datetime(2025, 1, 3, 0, 0, tzinfo=IST).timestamp()),
                ],
                "open_interest": [0, 0],
            },
        }
        self.calls = []

    def post(self, url, *, headers, payload, timeout_seconds):
        self.calls.append((url, dict(headers), dict(payload), timeout_seconds))
        return self.response


def write_csv(path, *rows):
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def instrument():
    return DhanHistoricalInstrument(
        symbol="NIFTY",
        security_id="13",
        exchange_segment="IDX_I",
        instrument="INDEX",
    )


def client(transport, **kwargs):
    return DhanHistoricalDailyClient(
        client_id="client",
        access_token="secret",
        entitlement_verified=True,
        transport=transport,
        min_request_interval_seconds=0,
        **kwargs,
    )


def test_dhan_daily_history_payload_uses_non_inclusive_to_date():
    transport = FakeHistoricalTransport()
    result = client(transport).fetch_daily(
        instrument(), date(2025, 1, 2), date(2025, 1, 3)
    )
    assert len(result) == 2
    url, headers, payload, _ = transport.calls[0]
    assert url == DHAN_HISTORICAL_URL
    assert headers["access-token"] == "secret"
    assert payload == {
        "securityId": "13",
        "exchangeSegment": "IDX_I",
        "instrument": "INDEX",
        "expiryCode": 0,
        "oi": False,
        "fromDate": "2025-01-02",
        "toDate": "2025-01-04",
    }


def test_timestamp_is_converted_to_india_session_date():
    candles = client(FakeHistoricalTransport()).fetch_daily(
        instrument(), date(2025, 1, 2), date(2025, 1, 3)
    )
    assert [candle.session_date for candle in candles] == [
        date(2025, 1, 2), date(2025, 1, 3)
    ]


def test_dhan_daily_history_chunks_requests_without_overlap():
    transport = FakeHistoricalTransport({"status": "success", "data": {
        "open": [], "high": [], "low": [], "close": [], "volume": [], "timestamp": []
    }})
    source = client(transport, max_days_per_request=2)
    source.fetch_daily(instrument(), date(2025, 1, 1), date(2025, 1, 5))
    assert len(transport.calls) == 3
    assert transport.calls[0][2]["fromDate"] == "2025-01-01"
    assert transport.calls[0][2]["toDate"] == "2025-01-03"
    assert transport.calls[1][2]["fromDate"] == "2025-01-03"
    assert transport.calls[1][2]["toDate"] == "2025-01-05"
    assert transport.calls[2][2]["fromDate"] == "2025-01-05"
    assert transport.calls[2][2]["toDate"] == "2025-01-06"


def test_dhan_response_mismatched_arrays_are_rejected():
    response = {"status": "success", "data": {
        "open": [100], "high": [101], "low": [99], "close": [100],
        "volume": [10, 20], "timestamp": [1735756200]
    }}
    with pytest.raises(DhanHistoricalError, match="mismatched"):
        client(FakeHistoricalTransport(response)).fetch_daily(
            instrument(), date(2025, 1, 2), date(2025, 1, 2)
        )


def test_dhan_response_rejects_bad_ohlc():
    response = {"status": "success", "data": {
        "open": [110], "high": [105], "low": [99], "close": [103],
        "volume": [10], "timestamp": [1735756200]
    }}
    with pytest.raises(DhanHistoricalError, match="schema validation"):
        client(FakeHistoricalTransport(response)).fetch_daily(
            instrument(), date(2025, 1, 2), date(2025, 1, 2)
        )


def test_dhan_failure_status_is_sanitized():
    transport = FakeHistoricalTransport(
        {"status": "failure", "remarks": "token secret"}
    )
    with pytest.raises(DhanHistoricalError, match="successful"):
        client(transport).fetch_daily(
            instrument(), date(2025, 1, 2), date(2025, 1, 2)
        )


def test_instrument_mapping_rejects_unsupported_expiry_code():
    with pytest.raises(ValueError, match="documented values"):
        DhanHistoricalInstrument("NIFTY", "13", "IDX_I", "INDEX", expiry_code=3)


def test_historical_candle_validates_ohlcv():
    with pytest.raises(ValueError, match="high must be"):
        HistoricalCandle(date(2025, 1, 2), "NIFTY", 100, 99, 90, 95, 10, 1)


def expected_sessions_for(bars):
    symbols = {bar.symbol for bar in bars}
    return {
        symbol: sorted({bar.session_date for bar in bars if bar.symbol == symbol})
        for symbol in symbols
    }


def make_bars(symbol, offset=0, source="dhanhq-historical-daily"):
    return [
        DailyBar(
            date(2025, 1, 1) + timedelta(days=index), symbol, 100 + index + offset,
            "INR", 1, source, True, True
        )
        for index in range(65)
    ]


def test_validator_accepts_entitled_adjusted_aligned_daily_bars():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    report = DailyDataValidator().validate(
        bars,
        symbols=("NIFTY", "BANKNIFTY"),
        minimum_return_observations=60,
        expected_sessions=expected_sessions_for(bars),
    )
    assert report.eligible
    assert report.common_return_observations == 64
    assert report.rejected_bar_count == 0


def test_validator_rejects_synthetic_or_unadjusted_or_unentitled_data():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    bars[0] = DailyBar(date(2025, 1, 1), "NIFTY", 100, "INR", 1, "test-fixture", True, True)
    bars[-1] = DailyBar(
        bars[-1].session_date, "BANKNIFTY", bars[-1].close, "INR", 1,
        "dhan", False, False
    )
    report = DailyDataValidator().validate(
        bars,
        symbols=("NIFTY", "BANKNIFTY"),
        minimum_return_observations=60,
        expected_sessions=expected_sessions_for(bars),
    )
    assert not report.eligible
    assert any("synthetic/test source" in reason for reason in report.errors)
    assert any("entitlement is not verified" in reason for reason in report.errors)


def test_validator_rejects_duplicate_sessions_and_insufficient_history():
    bars = make_bars("NIFTY")[:20] + make_bars("BANKNIFTY", 10)[:20]
    bars.append(bars[0])
    report = DailyDataValidator().validate(
        bars, symbols=("NIFTY", "BANKNIFTY"), minimum_return_observations=60
    )
    assert not report.eligible
    assert any("duplicate session" in reason for reason in report.errors)
    assert any("requires at least" in reason for reason in report.errors)


def test_validator_checks_supplied_exchange_calendar():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    expected = [date(2025, 1, 1) + timedelta(days=index) for index in range(66)]
    report = DailyDataValidator().validate(
        bars,
        symbols=("NIFTY", "BANKNIFTY"),
        minimum_return_observations=60,
        expected_sessions={"NIFTY": expected, "BANKNIFTY": expected},
    )
    assert not report.eligible
    assert any("missing 1 expected" in reason for reason in report.errors)


def test_unadjusted_dhan_candles_do_not_claim_adjustment():
    candle = HistoricalCandle(
        date(2025, 1, 2), "NIFTY", 100, 105, 99, 103, 1000, 1735756200
    )
    bars = client(FakeHistoricalTransport()).to_daily_bars(
        [candle], instrument(), corporate_action_adjusted=False
    )
    assert bars[0].adjusted is False
    assert bars[0].entitlement_verified is True

def test_instrument_registry_hashes_dated_file_and_rejects_duplicate_symbols(tmp_path):
    path = tmp_path / "instruments.csv"
    path.write_text(
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of\n"
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26\n",
        encoding="utf-8",
    )
    registry = DhanHistoricalInstrumentRegistry.from_csv(path)
    assert registry.get("nifty").security_id == "13"
    assert registry.source_as_of == date(2026, 12, 26)
    assert len(registry.source_file_sha256) == 64
    registry.require_current(date(2026, 12, 26), max_age_days=1)
    path.write_text(
        path.read_text(encoding="utf-8")
        + "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unique symbols"):
        DhanHistoricalInstrumentRegistry.from_csv(path)


def test_non_inr_history_requires_point_in_time_fx():
    us_instrument = DhanHistoricalInstrument(
        "SPX", "1", "IDX_I", "INDEX", currency="USD"
    )
    candle = HistoricalCandle(
        date(2025, 1, 2), "SPX", 100, 105, 99, 103, 1000, 1735756200
    )
    source = client(FakeHistoricalTransport())
    with pytest.raises(ValueError, match="point-in-time FX"):
        source.to_daily_bars([candle], us_instrument)
    converted = source.to_daily_bars([candle], us_instrument, fx_to_inr=85.0)
    assert converted[0].close_inr == pytest.approx(103 * 85.0)


def test_requested_open_interest_must_be_returned():
    response = {"status": "success", "data": {
        "open": [100], "high": [105], "low": [99], "close": [103],
        "volume": [10], "timestamp": [1735756200]
    }}
    with pytest.raises(DhanHistoricalError, match="omitted requested"):
        client(FakeHistoricalTransport(response)).fetch_daily(
            instrument(), date(2025, 1, 2), date(2025, 1, 2),
            include_open_interest=True,
        )


def test_instrument_registry_rejects_stale_snapshot(tmp_path):
    path = tmp_path / "instruments.csv"
    path.write_text(
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of\n"
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-20\n",
        encoding="utf-8",
    )
    registry = DhanHistoricalInstrumentRegistry.from_csv(path)
    with pytest.raises(DhanHistoricalError, match="stale"):
        registry.require_current(date(2026, 12, 26), max_age_days=1)



def test_dhan_history_rejects_out_of_order_timestamps():
    response = {"status": "success", "data": {
        "open": [100, 101], "high": [105, 106], "low": [99, 100],
        "close": [103, 104], "volume": [10, 20],
        "timestamp": [
            int(datetime(2025, 1, 3, tzinfo=IST).timestamp()),
            int(datetime(2025, 1, 2, tzinfo=IST).timestamp()),
        ],
    }}
    with pytest.raises(DhanHistoricalError, match="out-of-order"):
        client(FakeHistoricalTransport(response)).fetch_daily(
            instrument(), date(2025, 1, 2), date(2025, 1, 3)
        )


def test_registry_based_fetch_requires_fresh_mapping(tmp_path):
    path = tmp_path / "instruments.csv"
    path.write_text(
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of\n"
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26\n",
        encoding="utf-8",
    )
    registry = DhanHistoricalInstrumentRegistry.from_csv(path)
    transport = FakeHistoricalTransport()
    source = client(transport)
    candles = source.fetch_symbol_daily(
        registry, "NIFTY", date(2025, 1, 2), date(2025, 1, 3),
        as_of=date(2026, 12, 26),
    )
    assert len(candles) == 2
    assert transport.calls[0][2]["securityId"] == "13"


def test_validator_rejects_out_of_order_input_rows():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    first = bars[0]
    bars[0] = bars[2]
    bars[2] = first
    report = DailyDataValidator().validate(
        bars, symbols=("NIFTY", "BANKNIFTY"), minimum_return_observations=60
    )
    assert not report.eligible
    assert any("out-of-order daily sessions" in reason for reason in report.errors)


def test_validator_rejects_different_daily_valuation_dates():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    bars = [
        bar for bar in bars
        if not (bar.symbol == "BANKNIFTY" and bar.session_date == date(2025, 1, 10))
    ]
    report = DailyDataValidator().validate(
        bars, symbols=("NIFTY", "BANKNIFTY"), minimum_return_observations=60
    )
    assert not report.eligible
    assert any("session calendars are not aligned" in reason for reason in report.errors)

def test_validator_fails_closed_when_no_dated_calendar_is_supplied():
    bars = make_bars("NIFTY") + make_bars("BANKNIFTY", 10)
    report = DailyDataValidator().validate(
        bars, symbols=("NIFTY", "BANKNIFTY"), minimum_return_observations=60
    )
    assert not report.eligible
    assert any("dated exchange session calendar is required" in reason for reason in report.errors)


def test_exchange_calendar_csv_loader_checks_source_and_maps_venues(tmp_path):
    path = tmp_path / "calendar.csv"
    path.write_text(
        "venue,session_date,source,source_as_of,entitlement_verified\n"
        "NSE,2026-12-24,NSE_HOLIDAY_FILE,2026-12-26,true\n"
        "NSE,2026-12-26,NSE_HOLIDAY_FILE,2026-12-26,true\n"
        "MCX,2026-12-24,MCX_HOLIDAY_FILE,2026-12-26,true\n"
        "MCX,2026-12-26,MCX_HOLIDAY_FILE,2026-12-26,true\n",
        encoding="utf-8",
    )
    sessions = load_exchange_sessions_csv(
        path,
        symbols_to_venues={"NIFTY": "NSE", "GOLD": "MCX"},
        as_of=date(2026, 12, 26),
    )
    assert sessions["NIFTY"] == (date(2026, 12, 24), date(2026, 12, 26))
    assert sessions["GOLD"] == sessions["NIFTY"]


def test_exchange_calendar_loader_rejects_unverified_source(tmp_path):
    path = tmp_path / "calendar.csv"
    path.write_text(
        "venue,session_date,source,source_as_of,entitlement_verified\n"
        "NSE,2026-12-24,NSE_FILE,2026-12-26,false\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="not verified"):
        load_exchange_sessions_csv(
            path,
            symbols_to_venues={"NIFTY": "NSE"},
            as_of=date(2026, 12, 26),
        )


def test_dhan_candle_conversion_preserves_full_ohlcv_and_source_timestamp():
    candle = HistoricalCandle(
        date(2025, 1, 2), "NIFTY", 100, 105, 99, 103, 1000, 1735756200, 250000
    )
    bar = client(FakeHistoricalTransport()).to_daily_bars(
        [candle], instrument()
    )[0]
    assert (bar.open, bar.high, bar.low, bar.close) == (100, 105, 99, 103)
    assert bar.volume == 1000
    assert bar.open_interest == 250000
    assert bar.source_timestamp == 1735756200

def test_csv_loader_preserves_input_order_for_validator(tmp_path):
    path = tmp_path / "out_of_order.csv"
    path.write_text(
        "date,symbol,close,currency,fx_to_inr,source,entitlement_verified,adjusted\n"
        "2025-01-03,NIFTY,103,INR,1,vendor,true,true\n"
        "2025-01-02,NIFTY,102,INR,1,vendor,true,true\n",
        encoding="utf-8",
    )
    bars = load_daily_csv(path)
    assert [bar.session_date for bar in bars] == [
        date(2025, 1, 3), date(2025, 1, 2)
    ]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"client_id": ""},
        {"access_token": ""},
        {"timeout_seconds": 0},
        {"timeout_seconds": 61},
        {"max_days_per_request": 0},
        {"max_days_per_request": 366},
        {"min_request_interval_seconds": -1},
    ],
)
def test_dhan_client_rejects_invalid_configuration(kwargs):
    base = {
        "client_id": "client",
        "access_token": "token",
        "transport": FakeHistoricalTransport(),
    }
    base.update(kwargs)
    with pytest.raises(ValueError):
        DhanHistoricalDailyClient(**base)


def test_dhan_client_rejects_reversed_date_range_and_unknown_registry_symbol(tmp_path):
    source = client(FakeHistoricalTransport())
    with pytest.raises(ValueError, match="from_date"):
        source.fetch_daily(instrument(), date(2025, 1, 3), date(2025, 1, 2))
    path = tmp_path / "instruments.csv"
    write_csv(
        path,
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of",
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26",
    )
    registry = DhanHistoricalInstrumentRegistry.from_csv(path)
    with pytest.raises(DhanHistoricalError, match="not present"):
        registry.get("BANKNIFTY")
def test_dhan_registry_rejects_empty_bad_schema_and_mixed_source_dates(tmp_path):
    empty = tmp_path / "empty.csv"
    write_csv(
        empty,
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of",
    )
    with pytest.raises(ValueError, match="empty"):
        DhanHistoricalInstrumentRegistry.from_csv(empty)
    bad = tmp_path / "bad.csv"
    write_csv(bad, "symbol,security_id", "NIFTY,13")
    with pytest.raises(ValueError, match="mapping columns"):
        DhanHistoricalInstrumentRegistry.from_csv(bad)
    mixed = tmp_path / "mixed.csv"
    write_csv(
        mixed,
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of",
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26",
        "BANKNIFTY,25,IDX_I,INDEX,INR,0,2026-12-25",
    )
    with pytest.raises(ValueError, match="share one source_as_of"):
        DhanHistoricalInstrumentRegistry.from_csv(mixed)
def test_registry_fetch_rejects_future_to_date(tmp_path):
    path = tmp_path / "instruments.csv"
    write_csv(
        path,
        "symbol,security_id,exchange_segment,instrument,currency,expiry_code,source_as_of",
        "NIFTY,13,IDX_I,INDEX,INR,0,2026-12-26",
    )
    registry = DhanHistoricalInstrumentRegistry.from_csv(path)
    with pytest.raises(ValueError, match="after the requested as_of"):
        client(FakeHistoricalTransport()).fetch_symbol_daily(
            registry,
            "NIFTY",
            date(2026, 12, 25),
            date(2026, 12, 27),
            as_of=date(2026, 12, 26),
        )
def test_urllib_transport_rejects_non_allowlisted_endpoint():
    with pytest.raises(DhanHistoricalError, match="not allowlisted"):
        UrllibDhanHistoricalTransport().post(
            "https://example.com",
            headers={},
            payload={},
            timeout_seconds=1,
        )


def test_exchange_calendar_loader_rejects_duplicate_stale_and_missing_venue(tmp_path):
    duplicate = tmp_path / "duplicate.csv"
    write_csv(
        duplicate,
        "venue,session_date,source,source_as_of,entitlement_verified",
        "NSE,2026-12-24,NSE_FILE,2026-12-26,true",
        "NSE,2026-12-24,NSE_FILE,2026-12-26,true",
    )
    with pytest.raises(ValueError, match="duplicate calendar session"):
        load_exchange_sessions_csv(
            duplicate,
            symbols_to_venues={"NIFTY": "NSE"},
            as_of=date(2026, 12, 26),
        )
    valid = tmp_path / "valid.csv"
    write_csv(
        valid,
        "venue,session_date,source,source_as_of,entitlement_verified",
        "NSE,2026-12-24,NSE_FILE,2024-12-26,true",
    )
    with pytest.raises(ValueError, match="stale"):
        load_exchange_sessions_csv(
            valid,
            symbols_to_venues={"NIFTY": "NSE"},
            as_of=date(2026, 12, 26),
            max_calendar_age_days=1,
        )
    with pytest.raises(ValueError, match="no sessions for venue"):
        load_exchange_sessions_csv(
            valid,
            symbols_to_venues={"GOLD": "MCX"},
            as_of=date(2026, 12, 26),
            max_calendar_age_days=1000,
        )
def test_exchange_calendar_loader_rejects_future_session_and_mixed_source_dates(tmp_path):
    path = tmp_path / "calendar.csv"
    write_csv(
        path,
        "venue,session_date,source,source_as_of,entitlement_verified",
        "NSE,2026-12-27,NSE_FILE,2026-12-26,true",
    )
    with pytest.raises(ValueError, match="future session"):
        load_exchange_sessions_csv(
            path,
            symbols_to_venues={"NIFTY": "NSE"},
            as_of=date(2026, 12, 26),
        )
    write_csv(
        path,
        "venue,session_date,source,source_as_of,entitlement_verified",
        "NSE,2026-12-24,NSE_FILE,2026-12-26,true",
        "MCX,2026-12-24,MCX_FILE,2026-12-25,true",
    )
    with pytest.raises(ValueError, match="share one source_as_of"):
        load_exchange_sessions_csv(
            path,
            symbols_to_venues={"NIFTY": "NSE"},
            as_of=date(2026, 12, 26),
        )
