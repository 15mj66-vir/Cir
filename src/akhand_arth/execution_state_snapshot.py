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
