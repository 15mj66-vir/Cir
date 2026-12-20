from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.protective_checkpoint import ProtectiveCheckpointError, SQLiteProtectiveCheckpoint

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_checkpoint_persists_and_requires_two_healthy_cycles(tmp_path):
    path = tmp_path / "checkpoint.sqlite3"
    first = SQLiteProtectiveCheckpoint(path)
    assert first.load().recovery_required
    one = first.record(checked_at=NOW, outcome="OK")
    assert one.recovery_required
    second = SQLiteProtectiveCheckpoint(path)
    two = second.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    assert not two.recovery_required
    assert two.consecutive_healthy_cycles == 2


def test_degraded_cycle_and_long_gap_rearm_recovery(tmp_path):
    checkpoint = SQLiteProtectiveCheckpoint(tmp_path / "state.sqlite3")
    checkpoint.record(checked_at=NOW, outcome="OK")
    checkpoint.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    degraded = checkpoint.record(checked_at=NOW + timedelta(seconds=2), outcome="DEGRADED")
    assert degraded.recovery_required
    assert degraded.consecutive_healthy_cycles == 0
    gap = checkpoint.record(checked_at=NOW + timedelta(seconds=20), outcome="OK",
                             max_gap=timedelta(seconds=5))
    assert gap.recovery_required
    assert gap.consecutive_healthy_cycles == 1


def test_checkpoint_rejects_time_reversal_and_invalid_policy(tmp_path):
    checkpoint = SQLiteProtectiveCheckpoint(tmp_path / "state.sqlite3")
    checkpoint.record(checked_at=NOW, outcome="OK")
    with pytest.raises(ProtectiveCheckpointError, match="backwards"):
        checkpoint.record(checked_at=NOW - timedelta(seconds=1), outcome="OK")
    with pytest.raises(ProtectiveCheckpointError, match="policy"):
        checkpoint.record(checked_at=NOW + timedelta(seconds=1), outcome="OK",
                          recovery_cycles_required=0)
