from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.feed_health import (
    FeedHealthError,
    FeedStatus,
    allows_new_proposals,
    assess_feed_health,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def assess(age):
    return assess_feed_health(
        feed_name="nse-feed",
        last_message_at=NOW - age if age is not None else None,
        last_sequence=100,
        checked_at=NOW,
    )


def test_healthy_degraded_and_down_feed_states():
    healthy = assess(timedelta(seconds=1))
    degraded = assess(timedelta(seconds=3))
    down = assess(timedelta(seconds=7))
    assert healthy.status is FeedStatus.HEALTHY
    assert degraded.status is FeedStatus.DEGRADED
    assert down.status is FeedStatus.DOWN
    assert allows_new_proposals(healthy)
    assert not allows_new_proposals(degraded)
    assert not allows_new_proposals(down)


def test_missing_and_future_feed_messages_fail_closed():
    assert assess(None).status is FeedStatus.DOWN
    future = assess_feed_health(
        feed_name="feed",
        last_message_at=NOW + timedelta(seconds=5),
        last_sequence=1,
        checked_at=NOW,
    )
    assert future.status is FeedStatus.DOWN
    assert not allows_new_proposals(future)


def test_invalid_thresholds_rejected():
    with pytest.raises(FeedHealthError, match="cannot exceed"):
        assess_feed_health(
            feed_name="feed",
            last_message_at=NOW,
            last_sequence=1,
            checked_at=NOW,
            max_age=timedelta(seconds=2),
            degraded_age=timedelta(seconds=3),
        )
