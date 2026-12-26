"""Fail-closed structural quality checks for historical OHLCV bars."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any


def validate_historical_bars(
    bars: Sequence[Mapping[str, Any]],
    *,
    expected_session_id: str | None = None,
    expected_interval_seconds: int | None = None,
) -> dict[str, Any]:
    """Return a deterministic quality report for caller-supplied OHLCV bars.

    This checks structure and internal consistency only. It cannot establish
    exchange authenticity, calendar correctness, corporate-action adjustment,
    completeness of the source feed, or whether a bar was truly final.
    """
    if isinstance(bars, (str, bytes)) or not isinstance(bars, Sequence):
        raise ValueError("bars must be a sequence of OHLCV mappings")
    if expected_session_id is not None and (
        not isinstance(expected_session_id, str) or not expected_session_id.strip()
    ):
        raise ValueError("expected_session_id must be a non-empty string or None")
    if expected_interval_seconds is not None and (
        isinstance(expected_interval_seconds, bool)
        or not isinstance(expected_interval_seconds, int)
        or expected_interval_seconds <= 0
    ):
        raise ValueError("expected_interval_seconds must be a positive integer")

    issues: list[dict[str, Any]] = []
    parsed_timestamps: list[datetime | None] = []
    seen_timestamps: set[datetime] = set()

    def add_issue(index: int, code: str, field: str, message: str) -> None:
        issues.append(
            {"bar_index": index, "code": code, "field": field, "message": message}
        )

    for index, bar in enumerate(bars):
        if not isinstance(bar, Mapping):
            add_issue(index, "INVALID_ROW", "bar", "bar must be a mapping")
            parsed_timestamps.append(None)
            continue

        timestamp_value = bar.get("timestamp")
        parsed: datetime | None = None
        if not isinstance(timestamp_value, str):
            add_issue(index, "INVALID_TIMESTAMP", "timestamp", "timestamp must be ISO-8601 text")
        else:
            try:
                parsed = datetime.fromisoformat(timestamp_value.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    add_issue(
                        index,
                        "NAIVE_TIMESTAMP",
                        "timestamp",
                        "timestamp must include a timezone",
                    )
                    parsed = None
            except ValueError:
                add_issue(
                    index,
                    "INVALID_TIMESTAMP",
                    "timestamp",
                    "timestamp is not valid ISO-8601",
                )
        parsed_timestamps.append(parsed)
        if parsed is not None:
            if parsed in seen_timestamps:
                add_issue(index, "DUPLICATE_TIMESTAMP", "timestamp", "timestamp is duplicated")
            seen_timestamps.add(parsed)

        if bar.get("is_complete") is not True:
            add_issue(
                index,
                "INCOMPLETE_BAR",
                "is_complete",
                "bar must be explicitly marked complete",
            )

        if expected_session_id is not None and bar.get("session_id") != expected_session_id:
            add_issue(
                index,
                "SESSION_MISMATCH",
                "session_id",
                "bar session does not match expected session",
            )

        values: dict[str, float] = {}
        for field in ("open", "high", "low", "close", "volume"):
            value = bar.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                add_issue(index, "INVALID_NUMERIC", field, f"{field} must be numeric")
                continue
            if not math.isfinite(value):
                add_issue(index, "NON_FINITE", field, f"{field} must be finite")
                continue
            values[field] = float(value)

        if all(field in values for field in ("open", "high", "low", "close")):
            high = values["high"]
            low = values["low"]
            if low > high:
                add_issue(index, "INVALID_OHLC_RANGE", "low/high", "low cannot exceed high")
            else:
                for field in ("open", "close"):
                    if not low <= values[field] <= high:
                        add_issue(
                            index,
                            "OHLC_OUT_OF_RANGE",
                            field,
                            f"{field} must lie between low and high",
                        )
            if low < 0 or high < 0:
                add_issue(index, "NEGATIVE_PRICE", "low/high", "prices cannot be negative")
        if "volume" in values and values["volume"] < 0:
            add_issue(index, "NEGATIVE_VOLUME", "volume", "volume cannot be negative")

    previous: datetime | None = None
    for index, timestamp in enumerate(parsed_timestamps):
        if timestamp is None:
            previous = None
            continue
        if previous is not None:
            if timestamp <= previous:
                add_issue(
                    index,
                    "NON_MONOTONIC_TIMESTAMP",
                    "timestamp",
                    "timestamps must be strictly increasing",
                )
            elif expected_interval_seconds is not None:
                elapsed = (timestamp - previous).total_seconds()
                if elapsed > expected_interval_seconds:
                    add_issue(
                        index,
                        "TIMESTAMP_GAP",
                        "timestamp",
                        "gap exceeds expected bar interval",
                    )
                elif elapsed < expected_interval_seconds:
                    add_issue(
                        index,
                        "INTERVAL_MISMATCH",
                        "timestamp",
                        "spacing differs from expected bar interval",
                    )
        previous = timestamp

    blocking_codes = {
        "INVALID_ROW",
        "INVALID_TIMESTAMP",
        "NAIVE_TIMESTAMP",
        "DUPLICATE_TIMESTAMP",
        "NON_MONOTONIC_TIMESTAMP",
        "INCOMPLETE_BAR",
        "SESSION_MISMATCH",
        "INVALID_NUMERIC",
        "NON_FINITE",
        "INVALID_OHLC_RANGE",
        "OHLC_OUT_OF_RANGE",
        "NEGATIVE_PRICE",
        "NEGATIVE_VOLUME",
        "TIMESTAMP_GAP",
        "INTERVAL_MISMATCH",
    }
    blocking_count = sum(issue["code"] in blocking_codes for issue in issues)
    return {
        "status": "passed" if blocking_count == 0 else "failed",
        "is_valid": blocking_count == 0,
        "bar_count": len(bars),
        "issue_count": len(issues),
        "blocking_issue_count": blocking_count,
        "issues": issues,
        "validation_scope": "structural_ohlcv_only",
        "research_only": True,
    }
