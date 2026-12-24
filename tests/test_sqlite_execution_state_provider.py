from datetime import UTC, datetime, timedelta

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
}
