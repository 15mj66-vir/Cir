from __future__ import annotations

from akhand_arth.historical_bar_quality import validate_historical_bars


def make_bars(count: int = 3) -> list[dict[str, object]]:
    bars = []
    for index in range(count):
        price = 100.0 + index
        bars.append(
            {
                "timestamp": f"2026-01-01T09:{index:02d}:00+05:30",
                "is_complete": True,
                "session_id": "NSE-2026-01-01",
                "open": price,
                "high": price + 2,
                "low": price - 2,
                "close": price + 1,
                "volume": 1000,
            }
        )
    return bars


def test_valid_completed_ohlcv_passes() -> None:
    report = validate_historical_bars(
        make_bars(), expected_session_id="NSE-2026-01-01", expected_interval_seconds=60
    )
    assert report["status"] == "passed"
    assert report["is_valid"] is True
    assert report["issue_count"] == 0


def test_duplicate_timestamp_and_incomplete_bar_fail_closed() -> None:
    bars = make_bars()
    bars[1]["timestamp"] = bars[0]["timestamp"]
    bars[2]["is_complete"] = False
    report = validate_historical_bars(bars)
    codes = {issue["code"] for issue in report["issues"]}
    assert report["status"] == "failed"
    assert "DUPLICATE_TIMESTAMP" in codes
    assert "NON_MONOTONIC_TIMESTAMP" in codes
    assert "INCOMPLETE_BAR" in codes


def test_invalid_ohlc_and_negative_volume_are_reported() -> None:
    bars = make_bars()
    bars[1]["low"] = 500.0
    bars[1]["volume"] = -1
    report = validate_historical_bars(bars)
    codes = {issue["code"] for issue in report["issues"]}
    assert report["is_valid"] is False
    assert "INVALID_OHLC_RANGE" in codes
    assert "NEGATIVE_VOLUME" in codes


def test_missing_fields_and_session_mismatch_fail() -> None:
    bars = make_bars()
    del bars[1]["volume"]
    bars[2]["session_id"] = "OTHER"
    report = validate_historical_bars(
        bars, expected_session_id="NSE-2026-01-01"
    )
    codes = {issue["code"] for issue in report["issues"]}
    assert "INVALID_NUMERIC" in codes
    assert "SESSION_MISMATCH" in codes


def test_gap_beyond_expected_interval_fails() -> None:
    bars = make_bars()
    bars[2]["timestamp"] = "2026-01-01T09:05:00+05:30"
    report = validate_historical_bars(bars, expected_interval_seconds=60)
    assert report["is_valid"] is False
    assert "TIMESTAMP_GAP" in {issue["code"] for issue in report["issues"]}
