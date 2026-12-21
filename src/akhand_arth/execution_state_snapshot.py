"""Versioned safety-state snapshots consumed by the paper coordinator."""
from __future__ import annotations

import sqlite3
from contextlib import closing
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
    """Read both durable safety stores in one SQLite read transaction.

    The breaker and checkpoint adapters must point to the same file-backed
    SQLite database. A single read transaction provides one consistent
    database snapshot for both state/version pairs.
    """

    def __init__(self, *, breaker_store, checkpoint_store, clock):
        if breaker_store.database_path != checkpoint_store.database_path:
            raise ValueError("breaker and checkpoint stores must share one SQLite database")
        self.breaker_store = breaker_store
        self.checkpoint_store = checkpoint_store
        self.clock = clock

    def __call__(self) -> ExecutionStateSnapshot:
        with closing(sqlite3.connect(self.breaker_store.database_path, timeout=15)) as db:
            db.execute("BEGIN")
            breaker_row = db.execute(
                "SELECT state,reason,changed_at,version FROM breaker_state WHERE singleton_id=1"
            ).fetchone()
            checkpoint_row = db.execute(
                "SELECT last_cycle_at,last_outcome,recovery_required,state_version "
                "FROM protective_checkpoint WHERE singleton_id=1"
            ).fetchone()
            if breaker_row is None or checkpoint_row is None:
                raise RuntimeError("durable safety state is incomplete")
            observed_at = self.clock()
            recovery_ready = (
                checkpoint_row[0] is not None
                # A checkpoint from the future is not evidence of a healthy cycle.
                and datetime.fromisoformat(checkpoint_row[0]) <= observed_at
                and checkpoint_row[1] == "OK"
                and not bool(checkpoint_row[2])
            )
            return ExecutionStateSnapshot(
                breaker_state=BreakerState(breaker_row[0]),
                breaker_version=breaker_row[3],
                recovery_ready=recovery_ready,
                recovery_version=checkpoint_row[3],
                observed_at=observed_at,
            )
