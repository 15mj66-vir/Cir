"""Deterministic regime transition confirmation over ordered snapshots."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

_TRENDS = {"bullish", "bearish", "sideways", "unknown"}
_VOLS = {"low", "normal", "high", "unknown"}


def confirmed_regime_transitions(
    snapshots: Sequence[Mapping[str, Any]], *, confirmations: int = 2
) -> list[dict[str, str]]:
    """Return initial-regime and confirmed-transition events.

    Each snapshot must contain an ISO-8601 timezone-aware timestamp, trend_state,
    and volatility_state. Input must be strictly chronological. A candidate
    regime is accepted only after the requested number of consecutive identical
    classified snapshots. Unknown snapshots break a pending candidate but do
    not erase the last confirmed regime. This is a deterministic debounce, not
    a statistical false-positive guarantee.
    """
    if isinstance(confirmations, bool) or not isinstance(confirmations, int) or confirmations < 1:
        raise ValueError("confirmations must be a positive integer")
    if isinstance(snapshots, (str, bytes)) or not isinstance(snapshots, Sequence):
        raise ValueError("snapshots must be a sequence")

    parsed: list[tuple[datetime, str, str]] = []
    previous_time: datetime | None = None
    for index, snapshot in enumerate(snapshots):
        if not isinstance(snapshot, Mapping):
            raise ValueError(f"snapshot {index} must be a mapping")
        raw_time = snapshot.get("timestamp")
        if not isinstance(raw_time, str):
            raise ValueError(f"snapshot {index} timestamp must be an ISO-8601 string")
        try:
            timestamp = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"snapshot {index} timestamp is invalid") from exc
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError(f"snapshot {index} timestamp must include a timezone")
        if previous_time is not None and timestamp <= previous_time:
            raise ValueError("snapshot timestamps must be strictly increasing")
        previous_time = timestamp

        trend = snapshot.get("trend_state")
        volatility = snapshot.get("volatility_state")
        if (
            not isinstance(trend, str)
            or not isinstance(volatility, str)
            or trend not in _TRENDS
            or volatility not in _VOLS
        ):
            raise ValueError(f"snapshot {index} contains an invalid regime state")
        parsed.append((timestamp, trend, volatility))

    events: list[dict[str, str]] = []
    confirmed: tuple[str, str] | None = None
    candidate: tuple[str, str] | None = None
    candidate_count = 0
    candidate_since = ""

    for timestamp, trend, volatility in parsed:
        current = (trend, volatility)
        timestamp_text = timestamp.isoformat()
        if "unknown" in current:
            candidate = None
            candidate_count = 0
            candidate_since = ""
            continue
        if current != candidate:
            candidate = current
            candidate_count = 1
            candidate_since = timestamp_text
        else:
            candidate_count += 1

        if candidate_count < confirmations or current == confirmed:
            continue
        event_type = "initial_regime" if confirmed is None else "transition"
        events.append({
            "event_type": event_type,
            "effective_at": candidate_since,
            "confirmed_at": timestamp_text,
            "previous_trend_state": confirmed[0] if confirmed else "unknown",
            "previous_volatility_state": confirmed[1] if confirmed else "unknown",
            "trend_state": current[0],
            "volatility_state": current[1],
            "confirmation_count": str(confirmations),
        })
        confirmed = current
        candidate_count = 0
        candidate = None
        candidate_since = ""

    return events
