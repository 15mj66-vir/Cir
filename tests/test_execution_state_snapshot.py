from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.execution_state_snapshot import (
    ExecutionStateSnapshot,
    SafetySnapshotPolicy,
    validate_execution_state_snapshot,
)
from akhand_arth.market_data_circuit_breaker import BreakerState

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def snapshot(*, breaker_version=1, recovery_version=1, observed_at=NOW):
    return ExecutionStateSnapshot(
        breaker_state=BreakerState.CLOSED,
        breaker_version=breaker_version,
        recovery_ready=True,
        recovery_version=recovery_version,
        observed_at=observed_at,
    )


def test_snapshot_is_accepted_when_fresh_and_versions_are_monotonic():
    assert (
        validate_execution_state_snapshot(
            snapshot(breaker_version=3, recovery_version=8),
            checked_at=NOW + timedelta(milliseconds=500),
            previous_breaker_version=2,
            previous_recovery_version=8,
            policy=SafetySnapshotPolicy(max_age=timedelta(seconds=2)),
        )
        == ()
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (snapshot(observed_at=NOW - timedelta(seconds=5)), "snapshot is stale"),
        (snapshot(observed_at=NOW + timedelta(seconds=1)), "from the future"),
        (snapshot(breaker_version=1), "breaker state version regressed"),
        (snapshot(recovery_version=1), "recovery state version regressed"),
    ],
)
def test_snapshot_rejects_stale_future_or_regressing_state(state, expected):
    previous_breaker = 2 if "breaker" in expected else None
    previous_recovery = 2 if "recovery" in expected else None
    issues = validate_execution_state_snapshot(
        state,
        checked_at=NOW,
        previous_breaker_version=previous_breaker,
        previous_recovery_version=previous_recovery,
        policy=SafetySnapshotPolicy(max_age=timedelta(seconds=2)),
    )
    assert any(expected in issue for issue in issues)


def test_snapshot_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="timezone-aware"):
        snapshot(observed_at=datetime(2026, 12, 20, 12, 0))
