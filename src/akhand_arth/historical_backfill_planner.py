"""Calendar-aware planning of missing historical bars.

The planner only considers timestamps inside explicitly supplied trading
sessions. It never creates, downloads, or fabricates historical market data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from .historical_session_validator import TradingSession


class HistoricalBarReader(Protocol):
    def load(
        self,
        instrument_id: str,
        interval: timedelta,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        source_name: str | None = None,
    ) -> list[dict[str, float | str]]:
        """Read persisted bars for one instrument/source and UTC time range."""


@dataclass(frozen=True)
class BackfillWindow:
    start_utc: datetime
    end_utc: datetime
    missing_bars: int


@dataclass(frozen=True)
class HistoricalBackfillPlan:
    instrument_id: str
    source_name: str
    interval_seconds: int
    expected_bars: int
    present_bars: int
    missing_bars: int
    windows: tuple[BackfillWindow, ...]

    @property
    def complete(self) -> bool:
        return self.missing_bars == 0


def plan_calendar_backfill(
    store: HistoricalBarReader,
    instrument_id: str,
    source_name: str,
    sessions: tuple[TradingSession, ...] | list[TradingSession],
    *,
    interval: timedelta,
    max_missing_bars: int = 10_000,
    max_expected_bars: int = 1_000_000,
) -> HistoricalBackfillPlan:
    """Find missing bars inside verified sessions, excluding market closures."""
    seconds = interval.total_seconds()
    if seconds <= 0 or not seconds.is_integer():
        raise ValueError("interval must be a whole positive number of seconds")
    if not instrument_id.strip() or not source_name.strip():
        raise ValueError("instrument_id and source_name are required")
    if not sessions:
        raise ValueError("at least one explicit trading session is required")
    if max_missing_bars <= 0:
        raise ValueError("max_missing_bars must be positive")
    if max_expected_bars <= 0:
        raise ValueError("max_expected_bars must be positive")

    ordered = sorted(sessions, key=lambda item: item.start)
    normalized: list[tuple[datetime, datetime]] = []
    previous_end: datetime | None = None
    expected: list[datetime] = []
    for session in ordered:
        if session.start.tzinfo is None or session.start.utcoffset() is None:
            raise ValueError("session start must be timezone-aware")
        if session.end.tzinfo is None or session.end.utcoffset() is None:
            raise ValueError("session end must be timezone-aware")
        start = session.start.astimezone(UTC)
        end = session.end.astimezone(UTC)
        if start >= end:
            raise ValueError("session end must be later than start")
        if previous_end is not None and start < previous_end:
            raise ValueError("trading sessions must not overlap")
        if (end - start).total_seconds() % seconds:
            raise ValueError("session duration must be divisible by the bar interval")
        normalized.append((start, end))
        cursor = start
        while cursor < end:
            expected.append(cursor)
            cursor += interval
        previous_end = end

    if len(expected) > max_expected_bars:
        raise ValueError("session schedule exceeds configured expected-bar limit")

    start_range = normalized[0][0]
    end_range = normalized[-1][1] - interval
    rows = store.load(
        instrument_id,
        interval,
        start=start_range,
        end=end_range,
        source_name=source_name,
    )
    present: set[datetime] = set()
    for row in rows:
        raw_timestamp = row.get("time")
        if not isinstance(raw_timestamp, str):
            raise ValueError("stored historical bar has no ISO timestamp")
        try:
            timestamp = datetime.fromisoformat(raw_timestamp)
        except ValueError as exc:
            raise ValueError("stored historical bar has invalid timestamp") from exc
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("stored historical bar timestamp must be timezone-aware")
        present.add(timestamp.astimezone(UTC))

    missing = [timestamp for timestamp in expected if timestamp not in present]
    if len(missing) > max_missing_bars:
        raise ValueError("backfill plan exceeds configured missing-bar limit")

    windows: list[BackfillWindow] = []
    if missing:
        first = previous = missing[0]
        count = 1
        for timestamp in missing[1:]:
            if timestamp - previous != interval:
                windows.append(BackfillWindow(first, previous, count))
                first = timestamp
                count = 0
            previous = timestamp
            count += 1
        windows.append(BackfillWindow(first, previous, count))

    return HistoricalBackfillPlan(
        instrument_id=instrument_id,
        source_name=source_name,
        interval_seconds=int(seconds),
        expected_bars=len(expected),
        present_bars=len(expected) - len(missing),
        missing_bars=len(missing),
        windows=tuple(windows),
    )
