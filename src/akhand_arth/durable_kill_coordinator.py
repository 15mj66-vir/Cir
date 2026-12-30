"""Recoverable ordering protocol between the durable latch and paper state.

The latch is tripped before a caller mutates/cancels paper orders. If the
paper-state callback fails, the independent latch remains tripped and blocks
restart execution. Resume is allowed only after an explicit reconciliation
callback succeeds. This module does not claim a cross-database transaction.
"""
from __future__ import annotations

from collections.abc import Callable

from .emergency_kill_latch import EmergencyKillLatch


class DurableKillCoordinator:
    """Coordinate fail-closed kill and explicitly reconciled resume operations."""

    def __init__(self, latch: EmergencyKillLatch) -> None:
        self._latch = latch

    @property
    def tripped(self) -> bool:
        """Read durable state; propagate all storage/integrity failures."""
        return self._latch.tripped

    def trip_then_cancel(
        self,
        actor: str,
        reason: str,
        cancel_working_orders: Callable[[], None],
    ) -> None:
        """Durably trip first, then attempt paper-order cancellation.

        Cancellation failure is deliberately propagated. The independent latch
        remains tripped, so a restart cannot reopen the entry/fill gate.
        """
        self._latch.trip(actor, reason)
        cancel_working_orders()

    def reconcile_then_resume(
        self,
        actor: str,
        reconcile: Callable[[], bool],
        persist_resumed_state: Callable[[], None] | None = None,
    ) -> None:
        """Reset only after caller-provided reconciliation returns exactly True."""
        # Capture the generation before potentially slow reconciliation. Any
        # emergency trip during reconciliation increments it and fences this reset.
        expected_generation = self._latch.generation
        expected_generation = self._latch.generation
        if reconcile() is not True:
            raise RuntimeError("paper state reconciliation did not authorize resume")
        if persist_resumed_state is not None:
            persist_resumed_state()
        try:
            self._latch.reset(actor, expected_generation=expected_generation)
        except BaseException:
            # A reset failure may be ambiguous. Best-effort re-trip ensures the
            # next startup remains blocked; the caller also keeps its local gate shut.
            try:
                self._latch.trip(actor, "resume reset failed; fail-closed recovery")
            except BaseException:
                pass
            raise
