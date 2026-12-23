from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.feed_health import (
    FeedHealthError,
    FeedStatus,
    assess_feed_health,
)
from akhand_arth.market_data_circuit_breaker import (
    BreakerState,
    CircuitBreakerError,
    MarketDataCircuitBreaker,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def healthy(at=NOW, seq=101):
    return assess_feed_health(
        feed_name="nse",
        last_message_at=at,
        last_sequence=seq,
        checked_at=at,
    )


def test_sequence_gap_and_repeated_sequence_trip_feed_health():
    gap = assess_feed_health(
        feed_name="nse",
        last_message_at=NOW,
        last_sequence=103,
        previous_sequence=101,
        checked_at=NOW,
    )
    repeat = assess_feed_health(
        feed_name="nse",
        last_message_at=NOW,
        last_sequence=101,
        previous_sequence=101,
        checked_at=NOW,
    )
    assert gap.status is FeedStatus.DOWN
    assert "gap" in gap.reason
    assert repeat.status is FeedStatus.DOWN


def test_circuit_breaker_latches_open_until_manual_healthy_reset():
    breaker = MarketDataCircuitBreaker(started_at=NOW)
    assert breaker.allows_new_proposals(healthy())
    degraded = assess_feed_health(
        feed_name="nse",
        last_message_at=NOW - timedelta(seconds=3),
        last_sequence=100,
        checked_at=NOW,
    )
    assert breaker.observe(degraded).state is BreakerState.OPEN
    assert not breaker.allows_new_proposals(healthy())
    with pytest.raises(CircuitBreakerError, match="not HEALTHY"):
        breaker.manual_reset(health=degraded, operator="operator-1")
    recovered = healthy(NOW + timedelta(seconds=1), 102)
    reset = breaker.manual_reset(health=recovered, operator="operator-1")
    assert reset.state is BreakerState.CLOSED
    assert breaker.allows_new_proposals(recovered)


def test_reset_requires_operator_and_non_stale_evidence():
    breaker = MarketDataCircuitBreaker(started_at=NOW)
    breaker.observe(
        assess_feed_health(
            feed_name="nse",
            last_message_at=NOW - timedelta(seconds=8),
            last_sequence=100,
            checked_at=NOW,
        )
    )
    with pytest.raises(CircuitBreakerError, match="operator"):
        breaker.manual_reset(health=healthy(NOW + timedelta(seconds=1)), operator=" ")
    with pytest.raises(CircuitBreakerError, match="predates"):
        breaker.manual_reset(health=healthy(), operator="operator-1")


def test_invalid_sequence_values_rejected():
    with pytest.raises(FeedHealthError, match="previous_sequence"):
        assess_feed_health(
            feed_name="nse",
            last_message_at=NOW,
            last_sequence=2,
            previous_sequence=-1,
            checked_at=NOW,
        )


def test_durable_breaker_remains_open_after_restart(tmp_path):
    from akhand_arth.market_data_circuit_breaker import SQLiteCircuitBreakerStore

    database = tmp_path / "breaker.sqlite3"
    store = SQLiteCircuitBreakerStore(database)
    breaker = MarketDataCircuitBreaker(started_at=NOW, store=store)
    degraded = assess_feed_health(
        feed_name="nse",
        last_message_at=NOW - timedelta(seconds=3),
        last_sequence=100,
        checked_at=NOW,
    )
    breaker.observe(degraded)
    restarted = MarketDataCircuitBreaker(
        started_at=NOW + timedelta(seconds=1),
        store=SQLiteCircuitBreakerStore(database),
    )
    assert restarted.snapshot.state is BreakerState.OPEN
    assert restarted.snapshot.reason == degraded.reason
    assert not restarted.allows_new_proposals(healthy(NOW + timedelta(seconds=1)))
    recovered = healthy(NOW + timedelta(seconds=2), 103)
    restarted.manual_reset(health=recovered, operator="operator-1")
    after_reset = MarketDataCircuitBreaker(
        started_at=NOW + timedelta(seconds=3),
        store=SQLiteCircuitBreakerStore(database),
    )
    assert after_reset.snapshot.state is BreakerState.CLOSED
