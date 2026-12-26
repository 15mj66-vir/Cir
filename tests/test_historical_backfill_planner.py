from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.historical_backfill_planner import plan_calendar_backfill
from akhand_arth.historical_session_validator import TradingSession


class FakeHistoricalStore:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def load(self, instrument_id, interval, *, start=None, end=None, source_name=None):
        self.calls.append((instrument_id, interval, start, end, source_name))
        return self.rows


def stamp(day, hour, minute):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def test_planner_only_expects_bars_inside_explicit_sessions():
    sessions = [
        TradingSession(stamp(28, 3, 45), stamp(28, 3, 48)),
        TradingSession(stamp(30, 3, 45), stamp(30, 3, 47)),
    ]
    store = FakeHistoricalStore(
        [
            {"time": stamp(28, 3, 45).isoformat()},
            {"time": stamp(28, 3, 47).isoformat()},
            {"time": stamp(30, 3, 45).isoformat()},
        ]
    )
    plan = plan_calendar_backfill(
        store,
        "NIFTY-TEST",
        "licensed-vendor-A",
        sessions,
        interval=timedelta(minutes=1),
    )
    assert plan.expected_bars == 5
    assert plan.present_bars == 3
    assert plan.missing_bars == 2
    assert len(plan.windows) == 2
    assert plan.windows[0].start_utc == stamp(28, 3, 46)
    assert plan.windows[0].end_utc == stamp(28, 3, 46)
    assert plan.windows[1].start_utc == stamp(30, 3, 46)
    assert plan.windows[1].missing_bars == 1
    assert store.calls[0][0] == "NIFTY-TEST"
    assert store.calls[0][4] == "licensed-vendor-A"


def test_complete_history_returns_empty_plan():
    sessions = [TradingSession(stamp(28, 3, 45), stamp(28, 3, 48))]
    store = FakeHistoricalStore(
        [{"time": stamp(28, 3, minute).isoformat()} for minute in (45, 46, 47)]
    )
    plan = plan_calendar_backfill(
        store,
        "NIFTY-TEST",
        "source-A",
        sessions,
        interval=timedelta(minutes=1),
    )
    assert plan.complete
    assert plan.missing_bars == 0
    assert plan.windows == ()


def test_no_existing_bars_plans_one_contiguous_session_window():
    sessions = [TradingSession(stamp(28, 3, 45), stamp(28, 3, 48))]
    plan = plan_calendar_backfill(
        FakeHistoricalStore([]),
        "NIFTY-TEST",
        "source-A",
        sessions,
        interval=timedelta(minutes=1),
    )
    assert plan.missing_bars == 3
    assert plan.windows[0].start_utc == stamp(28, 3, 45)
    assert plan.windows[0].end_utc == stamp(28, 3, 47)
    assert plan.windows[0].missing_bars == 3


def test_planner_rejects_invalid_limits_sessions_and_identity():
    sessions = [TradingSession(stamp(28, 3, 45), stamp(28, 3, 48))]
    with pytest.raises(ValueError, match="instrument_id and source_name"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "", "source-A", sessions,
            interval=timedelta(minutes=1),
        )
    with pytest.raises(ValueError, match="explicit trading session"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "NIFTY", "source-A", [],
            interval=timedelta(minutes=1),
        )
    with pytest.raises(ValueError, match="max_missing_bars must be positive"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "NIFTY", "source-A", sessions,
            interval=timedelta(minutes=1), max_missing_bars=0,
        )
    with pytest.raises(ValueError, match="expected-bar limit"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "NIFTY", "source-A", sessions,
            interval=timedelta(minutes=1), max_expected_bars=2,
        )


def test_planner_rejects_overlapping_and_non_divisible_sessions():
    overlap = [
        TradingSession(stamp(28, 3, 45), stamp(28, 3, 47)),
        TradingSession(stamp(28, 3, 46), stamp(28, 3, 48)),
    ]
    with pytest.raises(ValueError, match="must not overlap"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "NIFTY", "source-A", overlap,
            interval=timedelta(minutes=1),
        )
    non_divisible = [
        TradingSession(
            stamp(28, 3, 45),
            datetime(2026, 12, 28, 3, 47, 30, tzinfo=UTC),
        )
    ]
    with pytest.raises(ValueError, match="divisible"):
        plan_calendar_backfill(
            FakeHistoricalStore([]), "NIFTY", "source-A", non_divisible,
            interval=timedelta(minutes=1),
        )


@pytest.mark.parametrize(
    "row, message",
    [
        ({}, "no ISO timestamp"),
        ({"time": "not-a-time"}, "invalid timestamp"),
        ({"time": "2026-12-28T03:45:00"}, "must be timezone-aware"),
    ],
)
def test_planner_rejects_untrustworthy_stored_timestamps(row, message):
    sessions = [TradingSession(stamp(28, 3, 45), stamp(28, 3, 48))]
    with pytest.raises(ValueError, match=message):
        plan_calendar_backfill(
            FakeHistoricalStore([row]),
            "NIFTY",
            "source-A",
            sessions,
            interval=timedelta(minutes=1),
        )


def test_planner_rejects_non_positive_interval():
    sessions = [TradingSession(stamp(28, 3, 45), stamp(28, 3, 48))]
    with pytest.raises(ValueError, match="whole positive number"):
        plan_calendar_backfill(
            FakeHistoricalStore([]),
            "NIFTY",
            "source-A",
            sessions,
            interval=timedelta(0),
        )
