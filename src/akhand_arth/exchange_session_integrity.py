"""Validate historical bars against caller-supplied exchange session calendars."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any


def _parse_aware(value: Any, *, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed


def validate_exchange_sessions(
    bars: Sequence[Mapping[str, Any]],
    sessions: Sequence[Mapping[str, Any]],
    *,
    bar_interval_seconds: int,
) -> dict[str, Any]:
    """Check bar membership in explicit session windows and scheduled breaks.

    Each session requires session_id, exchange, segment, open, close, and an
    optional breaks list containing {start, end}. All timestamps must be
    timezone-aware ISO-8601 strings. A bar timestamp denotes its start time.
    The caller must provide an authoritative, versioned calendar; this function
    does not fetch or authenticate one.
    """
    if isinstance(bars, (str, bytes)) or not isinstance(bars, Sequence):
        raise ValueError("bars must be a sequence")
    if isinstance(sessions, (str, bytes)) or not isinstance(sessions, Sequence):
        raise ValueError("sessions must be a sequence")
    if (
        isinstance(bar_interval_seconds, bool)
        or not isinstance(bar_interval_seconds, int)
        or bar_interval_seconds <= 0
    ):
        raise ValueError("bar_interval_seconds must be a positive integer")

    issues: list[dict[str, Any]] = []
    session_index: dict[str, dict[str, Any]] = {}

    def issue(index: int | None, code: str, field: str, message: str) -> None:
        issues.append(
            {"bar_index": index, "code": code, "field": field, "message": message}
        )

    for index, raw in enumerate(sessions):
        if not isinstance(raw, Mapping):
            raise ValueError(f"session {index} must be a mapping")
        session_id = raw.get("session_id")
        exchange = raw.get("exchange")
        segment = raw.get("segment")
        if not all(
            isinstance(item, str) and item.strip()
            for item in (session_id, exchange, segment)
        ):
            raise ValueError(
                f"session {index} requires non-empty session_id, exchange, and segment"
            )
        if session_id in session_index:
            raise ValueError(f"duplicate session_id: {session_id}")
        opened = _parse_aware(raw.get("open"), label=f"session {session_id} open")
        closed = _parse_aware(raw.get("close"), label=f"session {session_id} close")
        if closed <= opened:
            raise ValueError(f"session {session_id} close must be after open")
        raw_breaks = raw.get("breaks", [])
        if not isinstance(raw_breaks, list):
            raise ValueError(f"session {session_id} breaks must be a list")
        breaks: list[tuple[datetime, datetime]] = []
        for break_index, item in enumerate(raw_breaks):
            if not isinstance(item, Mapping):
                raise ValueError(f"session {session_id} break {break_index} must be a mapping")
            start = _parse_aware(item.get("start"), label=f"session {session_id} break start")
            end = _parse_aware(item.get("end"), label=f"session {session_id} break end")
            if start < opened or end > closed or end <= start:
                raise ValueError(
                    f"session {session_id} break must be inside session "
                    "and have positive duration"
                )
            breaks.append((start, end))
        breaks.sort()
        if any(breaks[i][0] < breaks[i - 1][1] for i in range(1, len(breaks))):
            raise ValueError(f"session {session_id} breaks cannot overlap")
        session_index[session_id] = {
            "exchange": exchange,
            "segment": segment,
            "open": opened,
            "close": closed,
            "breaks": breaks,
        }

    for index, bar in enumerate(bars):
        if not isinstance(bar, Mapping):
            issue(index, "INVALID_ROW", "bar", "bar must be a mapping")
            continue
        session_id = bar.get("session_id")
        session = session_index.get(session_id) if isinstance(session_id, str) else None
        if session is None:
            issue(
                index,
                "UNKNOWN_SESSION",
                "session_id",
                "bar session_id is not in supplied calendar",
            )
            continue
        if bar.get("exchange") is not None and bar["exchange"] != session["exchange"]:
            issue(
                index,
                "EXCHANGE_MISMATCH",
                "exchange",
                "bar exchange differs from session calendar",
            )
        if bar.get("segment") is not None and bar["segment"] != session["segment"]:
            issue(
                index,
                "SEGMENT_MISMATCH",
                "segment",
                "bar segment differs from session calendar",
            )
        try:
            started = _parse_aware(bar.get("timestamp"), label=f"bar {index} timestamp")
        except ValueError:
            issue(
                index,
                "INVALID_TIMESTAMP",
                "timestamp",
                "bar timestamp must be timezone-aware ISO-8601",
            )
            continue
        ended = started + timedelta(seconds=bar_interval_seconds)
        if started < session["open"] or ended > session["close"]:
            issue(
                index,
                "OUTSIDE_SESSION",
                "timestamp",
                "bar interval falls outside the supplied session window",
            )
            continue
        for break_start, break_end in session["breaks"]:
            if started < break_end and ended > break_start:
                issue(
                    index,
                    "SESSION_BREAK_OVERLAP",
                    "timestamp",
                    "bar interval overlaps a scheduled session break",
                )
                break

    blocking = len(issues)
    return {
        "status": "passed" if blocking == 0 else "failed",
        "is_valid": blocking == 0,
        "bar_count": len(bars),
        "session_count": len(session_index),
        "issue_count": blocking,
        "issues": issues,
        "calendar_basis": "caller_supplied_explicit_sessions",
        "validation_scope": "session_membership_and_breaks",
        "research_only": True,
    }
