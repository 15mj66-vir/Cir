"""Serialized in-process coordinator for guarded paper submissions."""
from __future__ import annotations

from datetime import datetime
from threading import RLock
from typing import Callable

from akhand_arth.contracts import ApprovalRecord, RiskDecision, TradeProposal
from akhand_arth.execution_guard import (
    ExecutionGuardDecision,
    evaluate_execution_guard,
)
from akhand_arth.market_data_circuit_breaker import BreakerState
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import (
    KillSwitchState,
    PaperExecutionEngine,
    PaperFill,
)


class ExecutionCoordinatorDenied(PermissionError):
    """The coordinator refused a paper submission."""


class PaperExecutionCoordinator:
    """Serializes this process's preflight and submit sequence.

    The callbacks are sampled while holding the coordinator lock. SQLite remains
    responsible for durable duplicate-proposal and kill-switch checks. This is
    not a distributed lock or a cross-database transaction.
    """

    def __init__(
        self,
        *,
        engine: PaperExecutionEngine,
        breaker_state_provider: Callable[[], BreakerState],
        recovery_ready_provider: Callable[[], bool],
    ) -> None:
        self.engine = engine
        self._breaker_state_provider = breaker_state_provider
        self._recovery_ready_provider = recovery_ready_provider
        self._lock = RLock()
        self.last_decision: ExecutionGuardDecision | None = None

    def submit(
        self,
        *,
        proposal: TradeProposal,
        approval: ApprovalRecord,
        risk: RiskDecision,
        checked_at: datetime,
        risk_budget: RiskBudget,
    ) -> PaperFill:
        with self._lock:
            kill_state = (
                self.engine.ledger.kill_switch
                if self.engine.ledger is not None
                else self.engine.kill_switch
            )
            decision = evaluate_execution_guard(
                proposal=proposal,
                approval=approval,
                risk=risk,
                breaker_state=self._breaker_state_provider(),
                kill_switch_state=kill_state,
                recovery_ready=self._recovery_ready_provider(),
                checked_at=checked_at,
            )
            self.last_decision = decision
            if not decision.allowed:
                raise ExecutionCoordinatorDenied(
                    "coordinator denied: " + "; ".join(decision.reasons)
                )
            if kill_state is not KillSwitchState.ARMED:
                raise ExecutionCoordinatorDenied("kill switch is not armed")
            return self.engine.submit(
                proposal, approval, checked_at, risk_budget
            )
