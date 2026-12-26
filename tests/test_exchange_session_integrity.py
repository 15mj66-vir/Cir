from __future__ import annotations

import pytest

from akhand_arth.exchange_session_integrity import validate_exchange_sessions


def session() -> dict[str, object]:
    return {
        "session_id": "NSE-2026-01-05",
        "exchange": "NSE",
        "segment": "EQ",
        "open": "2026-01-05T09:15:00+05:30",
        "close": "2026-01-05T15:30:00+05:30",
        "breaks": [
            {
                "start": "2026-01-05T12:00:00+05:30",
                "end": "2026-01-05T12:15:00+05:30",
            }
        ],
    }


def make_bar(timestamp: str) -> dict[str, object]:
    return {
        "timestamp": timestamp,
        "session_id": "NSE-2026-01-05",
        "exchange": "NSE",
        "segment": "EQ",
    }


def test_valid_session_membership_passes() -> None:
    bars = [
        make_bar("2026-01-05T09:15:00+05:30"),
        make_bar("2026-01-05T11:59:00+05:30"),
        make_bar("2026-01-05T12:15:00+05:30"),
        make_bar("2026-01-05T15:29:00+05:30"),
    ]
    result = validate_exchange_sessions(bars, [session()], bar_interval_seconds=60)
    assert result["status"] == "passed"
    assert result["is_valid"] is True


def test_bar_overlapping_scheduled_break_fails() -> None:
    bars = [make_bar("2026-01-05T12:00:00+05:30")]
    result = validate_exchange_sessions(bars, [session()], bar_interval_seconds=60)
    assert result["is_valid"] is False
    assert result["issues"][0]["code"] == "SESSION_BREAK_OVERLAP"


def test_bars_outside_session_and_unknown_session_fail() -> None:
    bars = [
        make_bar("2026-01-05T09:14:00+05:30"),
        {"timestamp": "2026-01-05T10:00:00+05:30", "session_id": "UNKNOWN"},
    ]
    result = validate_exchange_sessions(bars, [session()], bar_interval_seconds=60)
    codes = {item["code"] for item in result["issues"]}
    assert "OUTSIDE_SESSION" in codes
    assert "UNKNOWN_SESSION" in codes


def test_invalid_calendar_definition_is_rejected() -> None:
    bad = session()
    bad["close"] = "2026-01-05T09:00:00+05:30"
    with pytest.raises(ValueError, match="close must be after open"):
        validate_exchange_sessions([], [bad], bar_interval_seconds=60)


def test_duplicate_session_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate session_id"):
        validate_exchange_sessions([], [session(), session()], bar_interval_seconds=60)
