from __future__ import annotations

import pytest

from akhand_arth.durable_kill_coordinator import DurableKillCoordinator
from akhand_arth.emergency_kill_latch import EmergencyKillLatch


def test_trip_is_durable_before_order_cancellation(tmp_path) -> None:
    path = tmp_path / "kill.sqlite"
    latch = EmergencyKillLatch.provision(path)
    coordinator = DurableKillCoordinator(latch)
    observed: list[bool] = []

    coordinator.trip_then_cancel(
        "operator",
        "manual emergency stop",
        lambda: observed.append(coordinator.tripped),
    )

    assert observed == [True]
    assert coordinator.tripped is True
    latch.close()
    reopened = EmergencyKillLatch(path)
    try:
        assert reopened.tripped is True
    finally:
        reopened.close()


def test_cancellation_failure_leaves_durable_latch_tripped(tmp_path) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "kill.sqlite")
    coordinator = DurableKillCoordinator(latch)

    def fail_cancel() -> None:
        raise OSError("simulated paper-store interruption")

    with pytest.raises(OSError, match="simulated paper-store interruption"):
        coordinator.trip_then_cancel("operator", "emergency", fail_cancel)

    assert coordinator.tripped is True
    latch.close()


@pytest.mark.parametrize("reconciled", [False, None, 0, "yes"])
def test_resume_rejects_non_true_reconciliation(tmp_path, reconciled) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "kill.sqlite")
    coordinator = DurableKillCoordinator(latch)
    coordinator.trip_then_cancel("operator", "emergency", lambda: None)

    with pytest.raises(RuntimeError, match="reconciliation did not authorize"):
        coordinator.reconcile_then_resume("operator", lambda: reconciled)

    assert coordinator.tripped is True
    latch.close()


def test_resume_reconciles_before_reset(tmp_path) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "kill.sqlite")
    coordinator = DurableKillCoordinator(latch)
    coordinator.trip_then_cancel("operator", "emergency", lambda: None)
    order: list[str] = []

    def reconcile() -> bool:
        order.append("reconciled")
        return True

    coordinator.reconcile_then_resume(
        "operator",
        reconcile,
    )
    order.append("reset-complete")

    assert order == ["reconciled", "reset-complete"]
    assert coordinator.tripped is False
    latch.close()


def test_resume_generation_fences_trip_during_reconciliation(tmp_path) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "generation.sqlite")
    coordinator = DurableKillCoordinator(latch)
    coordinator.trip_then_cancel("operator", "initial emergency", lambda: None)

    def reconcile_with_new_emergency() -> bool:
        latch.trip("second-operator", "new emergency during reconciliation")
        return True

    with pytest.raises(RuntimeError, match="generation changed; stale resume rejected"):
        coordinator.reconcile_then_resume(
            "operator", reconcile_with_new_emergency
        )

    assert coordinator.tripped is True
    assert latch.generation == 3  # initial trip, concurrent trip, fail-closed re-trip
    latch.close()


def test_reset_requires_current_generation_when_fenced(tmp_path) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "generation-reset.sqlite")
    latch.trip("operator", "first emergency")
    stale_generation = latch.generation
    latch.trip("operator", "newer emergency")

    with pytest.raises(RuntimeError, match="generation changed; stale resume rejected"):
        latch.reset("operator", expected_generation=stale_generation)

    assert latch.tripped is True
    assert latch.generation == stale_generation + 1
    latch.close()


def test_stale_resume_cannot_clear_a_newer_emergency_trip(tmp_path) -> None:
    latch = EmergencyKillLatch.provision(tmp_path / "generation-fence.sqlite")
    coordinator = DurableKillCoordinator(latch)
    coordinator.trip_then_cancel("operator-a", "initial emergency", lambda: None)

    def reconcile_with_new_trip() -> bool:
        latch.trip("operator-b", "new emergency during reconciliation")
        return True

    with pytest.raises(RuntimeError, match="generation changed; stale resume rejected"):
        coordinator.reconcile_then_resume("operator-a", reconcile_with_new_trip)

    assert coordinator.tripped is True
    latch.close()
