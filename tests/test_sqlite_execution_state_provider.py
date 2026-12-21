from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.execution_state_snapshot import SQLiteExecutionStateProvider
from akhand_arth.market_data_circuit_breaker import (
    BreakerSnapshot,
    BreakerState,
    SQLiteCircuitBreakerStore,
)
from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_provider_uses_durable_versions_and_recovery_state(tmp_path):
    database = tmp_path / "shared-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    checkpoint_store.record(checked_at=NOW, outcome="OK")
    checkpoint_store.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")

    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW + timedelta(seconds=1),
    )
    state = provider()
    assert state.breaker_state is BreakerState.CLOSED
    assert state.breaker_version == 1
    assert state.recovery_ready
    assert state.recovery_version == 2


def test_provider_observes_durable_breaker_trip_after_another_instance(tmp_path):
    database = tmp_path / "shared-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    checkpoint_store.record(checked_at=NOW, outcome="OK")
    checkpoint_store.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    breaker_store.save(BreakerSnapshot(BreakerState.OPEN, "feed down", NOW + timedelta(seconds=2)))

    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW + timedelta(seconds=2),
    )
    state = provider()
    assert state.breaker_state is BreakerState.OPEN
    assert state.breaker_version == 2


def test_provider_marks_recovery_unready_after_checkpoint_degradation(tmp_path):
    database = tmp_path / "shared-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    checkpoint_store.record(checked_at=NOW, outcome="OK")
    checkpoint_store.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    checkpoint_store.record(checked_at=NOW + timedelta(seconds=2), outcome="DEGRADED")

    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW + timedelta(seconds=2),
    )
    state = provider()
    assert not state.recovery_ready
    assert state.recovery_version == 3


def test_breaker_versions_are_monotonic_across_store_instances(tmp_path):
    database = tmp_path / "shared-safety.db"
    first = SQLiteCircuitBreakerStore(database)
    second = SQLiteCircuitBreakerStore(database)
    with ThreadPoolExecutor(max_workers=8) as pool:
        versions = list(pool.map(
            lambda index: (first if index % 2 else second).save(
                BreakerSnapshot(BreakerState.OPEN, f"event-{index}", NOW)
            ),
            range(32),
        ))
    assert sorted(versions) == list(range(1, 33))
    assert second.load_versioned()[1] == 32


def test_checkpoint_versions_are_monotonic_across_store_instances(tmp_path):
    database = tmp_path / "shared-safety.db"
    first = SQLiteProtectiveCheckpoint(database)
    second = SQLiteProtectiveCheckpoint(database)
    with ThreadPoolExecutor(max_workers=8) as pool:
        versions = list(pool.map(
            lambda index: (first if index % 2 else second).record(
                checked_at=NOW, outcome="OK"
            ).state_version,
            range(32),
        ))
    assert sorted(versions) == list(range(1, 33))
    assert second.load().state_version == 32


def test_provider_fails_closed_when_any_store_is_missing(tmp_path):
    database = tmp_path / "shared-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW,
    )
    with pytest.raises(RuntimeError, match="incomplete"):
        provider()
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    assert not provider().recovery_ready  # no healthy cycle recorded yet


def test_breaker_store_rejects_unusable_state(tmp_path):
    store = SQLiteCircuitBreakerStore(tmp_path / "b.db")
    for bad in (
        BreakerSnapshot("CLOSED?", "x", NOW),
        BreakerSnapshot(BreakerState.OPEN, " ", NOW),
        BreakerSnapshot(BreakerState.OPEN, "x", NOW.replace(tzinfo=None)),
    ):
        with pytest.raises(ValueError):
            store.save(bad)
    assert store.load() is None


def test_provider_rejects_stores_on_different_databases(tmp_path):
    with pytest.raises(ValueError, match="share one SQLite database"):
        SQLiteExecutionStateProvider(
            breaker_store=SQLiteCircuitBreakerStore(tmp_path / "one.db"),
            checkpoint_store=SQLiteProtectiveCheckpoint(tmp_path / "two.db"),
            clock=lambda: NOW,
        )


def test_future_checkpoint_does_not_enable_recovery(tmp_path):
    database = tmp_path / "shared-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    late = NOW + timedelta(minutes=1)
    checkpoint_store.record(checked_at=late, outcome="OK")
    checkpoint_store.record(checked_at=late, outcome="OK")
    assert not checkpoint_store.load().recovery_required
    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW,
    )
    assert not provider().recovery_ready
