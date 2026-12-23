"""Feed health state machine; unhealthy feeds block new risk-taking decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class FeedHealthError(ValueError):
    "Raised for invalid feed health inputs."


class FeedStatus(StrEnum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"


@dataclass(frozen=True)
class FeedHealth:
    feed_name: str
    status: FeedStatus
    last_message_at: datetime | None
    last_sequence: int | None
    checked_at: datetime
    reason: str


def assess_feed_health(
    *,
    feed_name: str,
    last_message_at: datetime | None,
    last_sequence: int | None,
    checked_at: datetime,
    max_age: timedelta = timedelta(seconds=5),
    degraded_age: timedelta = timedelta(seconds=2),
    previous_sequence: int | None = None,
) -> FeedHealth:
    if not feed_name.strip():
        raise FeedHealthError("feed_name is required")
    if checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise FeedHealthError("checked_at must be timezone-aware")
    if max_age.total_seconds() <= 0 or degraded_age.total_seconds() < 0:
        raise FeedHealthError("invalid feed age thresholds")
    if degraded_age > max_age:
        raise FeedHealthError("degraded_age cannot exceed max_age")
    if last_sequence is not None and last_sequence < 0:
        raise FeedHealthError("last_sequence must be non-negative")
    if previous_sequence is not None and previous_sequence < 0:
        raise FeedHealthError("previous_sequence must be non-negative")
    if previous_sequence is not None and last_sequence is not None:
        if last_sequence <= previous_sequence:
            return FeedHealth(
                feed_name,
                FeedStatus.DOWN,
                last_message_at,
                last_sequence,
                checked_at,
                "feed sequence did not advance",
            )
        if last_sequence != previous_sequence + 1:
            return FeedHealth(
                feed_name,
                FeedStatus.DOWN,
                last_message_at,
                last_sequence,
                checked_at,
                "feed sequence gap detected",
            )
    if last_message_at is None:
        return FeedHealth(
            feed_name, FeedStatus.DOWN, None, last_sequence, checked_at, "no feed message received"
        )
    if last_message_at.tzinfo is None or last_message_at.utcoffset() is None:
        raise FeedHealthError("last_message_at must be timezone-aware")
    age = checked_at - last_message_at
    if age.total_seconds() < -1:
        return FeedHealth(
            feed_name,
            FeedStatus.DOWN,
            last_message_at,
            last_sequence,
            checked_at,
            "feed timestamp is in the future",
        )
    if age > max_age:
        return FeedHealth(
            feed_name,
            FeedStatus.DOWN,
            last_message_at,
            last_sequence,
            checked_at,
            "feed heartbeat is stale",
        )
    if age > degraded_age:
        return FeedHealth(
            feed_name,
            FeedStatus.DEGRADED,
            last_message_at,
            last_sequence,
            checked_at,
            "feed heartbeat is delayed",
        )
    return FeedHealth(
        feed_name,
        FeedStatus.HEALTHY,
        last_message_at,
        last_sequence,
        checked_at,
        "feed heartbeat is current",
    )


def allows_new_proposals(health: FeedHealth) -> bool:
    """Only HEALTHY feeds may support creation of new trade proposals."""
    return health.status is FeedStatus.HEALTHY
