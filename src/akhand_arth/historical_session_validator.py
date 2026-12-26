"""Explicit-session calendar validation for caller-supplied historical bars.

No exchange holidays, trading hours, or special sessions are inferred. Callers
must supply authoritative, timezone-aware session windows for the instrument.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class TradingSession:
    """One explicitly supplied trading window; end is exclusive."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.start.utcoffset() is None:
            raise ValueError("session start must be timezone-aware")
        if self.end.tzinfo is None or self.end.utcoffset() is None:
            raise ValueError("session end must be timezone-aware")
        if self.start >= self.end:
            raise ValueError("session end must be later than start")


@dataclass(frozen=True)
class SessionValidationReport:
    ready: bool
    expected_bars: int
    observed_bars: int
    missing_timestamps: tuple[str, ...]
    outside_session_timestamps: tuple[str, ...]
    duplicate_timestamps: tuple[str, ...]
    unordered_timestamps: tuple[str, ...]


def validate_session_coverage(
    timestamps: tuple[datetime, ...] | list[datetime],
    *,
    sessions: tuple[TradingSession, ...] | list[TradingSession],
    interval: timedelta,
) -> SessionValidationReport:
    """Compare observed bars to a caller-supplied, explicit session schedule."""
    seconds = interval.total_seconds()
    if seconds <= 0 or not seconds.is_integer():
        raise ValueError("interval must be a whole positive number of seconds")
    if not sessions:
        raise ValueError("at least one explicit trading session is required")

    ordered_sessions = sorted(sessions, key=lambda item: item.start)
    normalized_sessions: list[tuple[datetime, datetime]] = []
    expected: set[datetime] = set()
    previous_end: datetime | None = None
    for session in ordered_sessions:
        start = session.start.astimezone(session.end.tzinfo)
        end = session.end.astimezone(session.end.tzinfo)
        if previous_end is not None and start < previous_end:
            raise ValueError("trading sessions must not overlap")
        if (end - start).total_seconds() % seconds:
            raise ValueError("session duration must be divisible by the bar interval")
        normalized_sessions.append((start, end))
        cursor = start
        while cursor < end:
            expected.add(cursor)
            cursor += interval
        previous_end = end

    observed: list[datetime] = []
    outside: list[str] = []
    duplicates: list[str] = []
    unordered: list[str] = []
    seen: set[datetime] = set()
    previous: datetime | None = None
    for timestamp in timestamps:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("observed bar timestamps must be timezone-aware")
        normalized = timestamp.astimezone(normalized_sessions[0][0].tzinfo)
        if normalized in seen:
            duplicates.append(normalized.isoformat())
            continue
        seen.add(normalized)
        if previous is not None and normalized < previous:
            unordered.append(normalized.isoformat())
        previous = normalized
        if not any(start <= normalized < end for start, end in normalized_sessions):
            outside.append(normalized.isoformat())
        else:
            observed.append(normalized)

    missing = sorted(expected - set(observed))
    return SessionValidationReport(
        ready=bool(observed) and not missing and not outside and not duplicates and not unordered,
        expected_bars=len(expected),
        observed_bars=len(observed),
        missing_timestamps=tuple(item.isoformat() for item in missing),
        outside_session_timestamps=tuple(outside),
        duplicate_timestamps=tuple(duplicates),
        unordered_timestamps=tuple(unordered),
    )
