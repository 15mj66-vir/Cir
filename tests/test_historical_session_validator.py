# ruff: noqa: I001

from datetime import datetime, timedelta, timezone

import pytest

from akhand_arth.historical_session_validator import (
    TradingSession,
    validate_session_coverage,
)


IST = timezone(timedelta(hours=5, minutes=30))


def session():
    return TradingSession(
        datetime(2026, 12, 28, 9, 15, tzinfo=IST),
        datetime(2026, 12, 28, 9, 18, tzinfo=IST),
    )


def test_complete_explicit_session_coverage_passes():
    times = [
        datetime(2026, 12, 28, 9, minute, tzinfo=IST)
        for minute in (15, 16, 17)
    ]
    report = validate_session_coverage(
        times, sessions=[session()], interval=timedelta(minutes=1)
    )
    assert report.ready
    assert report.expected_bars == report.observed_bars == 3


def test_missing_bar_blocks_session_coverage():
    times = [
        datetime(2026, 12, 28, 9, 15, tzinfo=IST),
        datetime(2026, 12, 28, 9, 17, tzinfo=IST),
    ]
    report = validate_session_coverage(
        times, sessions=[session()], interval=timedelta(minutes=1)
    )
    assert not report.ready
    assert report.missing_timestamps == ("2026-12-28T09:16:00+05:30",)


def test_out_of_session_bar_blocks_coverage():
    times = [
        datetime(2026, 12, 28, 9, 15, tzinfo=IST),
        datetime(2026, 12, 28, 9, 18, tzinfo=IST),
    ]
    report = validate_session_coverage(
        times, sessions=[session()], interval=timedelta(minutes=1)
    )
    assert not report.ready
    assert report.outside_session_timestamps == ("2026-12-28T09:18:00+05:30",)


def test_duplicate_and_unordered_bars_are_reported():
    first = datetime(2026, 12, 28, 9, 15, tzinfo=IST)
    second = datetime(2026, 12, 28, 9, 16, tzinfo=IST)
    report = validate_session_coverage(
        [first, second, first],
        sessions=[session()],
        interval=timedelta(minutes=1),
    )
    assert not report.ready
    assert report.duplicate_timestamps == (first.isoformat(),)


def test_session_input_must_be_explicit_and_valid():
    with pytest.raises(ValueError, match="at least one explicit"):
        validate_session_coverage([], sessions=[], interval=timedelta(minutes=1))
    with pytest.raises(ValueError, match="timezone-aware"):
        TradingSession(datetime(2026, 12, 28, 9, 15), datetime(2026, 12, 28, 9, 18))
    with pytest.raises(ValueError, match="divisible"):
        validate_session_coverage(
            [], sessions=[session()], interval=timedelta(seconds=70)
        )


def test_unordered_bars_are_reported():
    first = datetime(2026, 12, 28, 9, 15, tzinfo=IST)
    second = datetime(2026, 12, 28, 9, 16, tzinfo=IST)
    third = datetime(2026, 12, 28, 9, 17, tzinfo=IST)
    report = validate_session_coverage(
        [first, third, second],
        sessions=[session()],
        interval=timedelta(minutes=1),
    )
    assert not report.ready
    assert report.unordered_timestamps == (second.isoformat(),)


def test_session_end_timezone_and_order_are_validated():
    with pytest.raises(ValueError, match="session end must be timezone-aware"):
        TradingSession(
            datetime(2026, 12, 28, 9, 15, tzinfo=IST),
            datetime(2026, 12, 28, 9, 18),
        )
    with pytest.raises(ValueError, match="session end must be later than start"):
        TradingSession(
            datetime(2026, 12, 28, 9, 18, tzinfo=IST),
            datetime(2026, 12, 28, 9, 15, tzinfo=IST),
        )


@pytest.mark.parametrize("interval", [timedelta(0), timedelta(seconds=-1)])
def test_non_positive_bar_intervals_are_rejected(interval):
    with pytest.raises(ValueError, match="whole positive number"):
        validate_session_coverage([], sessions=[session()], interval=interval)


def test_overlapping_explicit_sessions_are_rejected():
    sessions = [
        TradingSession(
            datetime(2026, 12, 28, 9, 15, tzinfo=IST),
            datetime(2026, 12, 28, 9, 17, tzinfo=IST),
        ),
        TradingSession(
            datetime(2026, 12, 28, 9, 16, tzinfo=IST),
            datetime(2026, 12, 28, 9, 18, tzinfo=IST),
        ),
    ]
    with pytest.raises(ValueError, match="must not overlap"):
        validate_session_coverage(
            [], sessions=sessions, interval=timedelta(minutes=1)
        )


def test_naive_observed_timestamp_is_rejected():
    with pytest.raises(ValueError, match="observed bar timestamps must be timezone-aware"):
        validate_session_coverage(
            [datetime(2026, 12, 28, 9, 15)],
            sessions=[session()],
            interval=timedelta(minutes=1),
        )
