from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.bars import Bar
from akhand_arth.multi_timeframe import (
    Timeframe,
    build_multi_timeframe_report,
    calculate_timeframe_levels,
)


def bars(count=21):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        Bar(
            time=start + timedelta(minutes=i),
            open=100 + i,
            high=102 + i,
            low=99 + i,
            close=101 + i,
            volume=1000,
        )
        for i in range(count)
    ]


def test_calculates_previous_candle_pivot_and_rolling_range():
    result = calculate_timeframe_levels(Timeframe.M5, bars(), lookback=20)
    assert result.previous_high == 121
    assert result.previous_low == 118
    assert result.previous_close == 120
    assert result.pivot == pytest.approx((121 + 118 + 120) / 3)
    assert result.resistance_1 == pytest.approx(2 * result.pivot - 118)
    assert result.support_1 == pytest.approx(2 * result.pivot - 121)
    assert result.rolling_high == 122
    assert result.rolling_low == 100


def test_report_keeps_timeframes_separate():
    data = bars()
    report = build_multi_timeframe_report(
        "NSE:TEST",
        {Timeframe.M5: data, Timeframe.H1: data[::2]},
        lookback=5,
    )
    assert report.instrument_id == "NSE:TEST"
    assert {item.timeframe for item in report.levels} == {Timeframe.M5, Timeframe.H1}


def test_rejects_insufficient_bars():
    with pytest.raises(ValueError, match="completed bars"):
        calculate_timeframe_levels(Timeframe.DAILY, bars(5), lookback=5)


def test_rejects_non_increasing_timestamps():
    data = bars()
    data[5] = data[4]
    with pytest.raises(ValueError, match="strictly increasing"):
        calculate_timeframe_levels(Timeframe.M5, data, lookback=5)


def test_rejects_too_small_lookback():
    with pytest.raises(ValueError, match="at least 2"):
        calculate_timeframe_levels(Timeframe.M1, bars(), lookback=1)


def test_report_requires_timeframe():
    with pytest.raises(ValueError, match="at least one timeframe"):
        build_multi_timeframe_report("NSE:TEST", {})
