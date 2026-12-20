"""Versioned safety-state snapshots consumed by the paper coordinator."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from akhand_arth.market_data_circuit_breaker import BreakerState


@dataclass(frozen=True)
class ExecutionStateSnapshot:
    """One coherent read of safety state and its monotonic source versions."""

    breaker_state: BreakerState
    breaker_version: int
    recovery_ready: bool
    recovery_version: int
    observed_at: datetime

    def __post_init__(self) -> None:
        if self.breaker_version < 0 or self.recovery_version < 0:
            raise ValueError("safety-state versions must be non-negative")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("safety-state observed_at must be timezone-aware")


@dataclass(frozen=True)
class SafetySnapshotPolicy:
    max_age: timedelta = timedelta(seconds=2)

    def __post_init__(self) -> None:
        if self.max_age.total_seconds() <= 0:
            raise ValueError("max_age must be positive")


def validate_execution_state_snapshot(
    snapshot: ExecutionStateSnapshot,
    *,
    checked_at: datetime,
    previous_breaker_version: int | None,
    previous_recovery_version: int | None,
    policy: SafetySnapshotPolicy,
) -> tuple[str, ...]:
    """Reject stale, future-dated, or regressing safety-state versions."""
    if checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise ValueError("checked_at must be timezone-aware")
    reasons: list[str] = []
    age = checked_at - snapshot.observed_at
    if age < timedelta(0):
        reasons.append("safety-state snapshot is from the future")
    elif age > policy.max_age:
        reasons.append("safety-state snapshot is stale")
    if (
        previous_breaker_version is not None
        and snapshot.breaker_version < previous_breaker_version
    ):
        reasons.append("breaker state version regressed")
    if (
        previous_recovery_version is not None
        and snapshot.recovery_version < previous_recovery_version
    ):
        reasons.append("recovery state version regressed")
    return tuple(reasons)


class SQLiteExecutionStateProvider:
    """Build snapshots from the durable breaker and checkpoint stores.

    Reads each store's persisted version on every call. Use a shared database
    file for both stores to keep SQLite's locking domain local; this provider
    still does not claim a cross-table atomic snapshot.
    """

    def __init__(self, *, breaker_store, checkpoint_store, clock):
        self.breaker_store = breaker_store
        self.checkpoint_store = checkpoint_store
        self.clock = clock

    def __call__(self) -> ExecutionStateSnapshot:
        breaker_snapshot, breaker_version = self.breaker_store.load_versioned()
        checkpoint = self.checkpoint_store.load()
        if breaker_snapshot is None:
            raise RuntimeError("durable breaker state is missing")
        recovery_ready = (
            checkpoint.last_cycle_at is not None
            and checkpoint.last_outcome == "OK"
            and not checkpoint.recovery_required
        )
        return ExecutionStateSnapshot(
            breaker_state=breaker_snapshot.state,
            breaker_version=breaker_version,
            recovery_ready=recovery_ready,
            recovery_version=checkpoint.state_version,
            observed_at=self.clock(),
        )
