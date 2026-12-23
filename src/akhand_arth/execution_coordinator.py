"""Serialized in-process coordinator for guarded paper submissions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from threading import RLock

from akhand_arth.contracts import ApprovalRecord, RiskDecision, TradeProposal
from akhand_arth.execution_audit import SQLiteExecutionAudit
from akhand_arth.execution_guard import ExecutionGuardDecision, evaluate_execution_guard
from akhand_arth.execution_lease import SQLiteExecutionLease
from akhand_arth.execution_state_snapshot import (
    ExecutionStateSnapshot,
    SafetySnapshotPolicy,
    validate_execution_state_snapshot,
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
    """Serialize local paper submissions and optionally fence ledger writes."""

    def __init__(
        self,
        *,
        engine: PaperExecutionEngine,
        breaker_state_provider: Callable[[], BreakerState] | None = None,
        recovery_ready_provider: Callable[[], bool] | None = None,
        state_snapshot_provider: Callable[[], ExecutionStateSnapshot] | None = None,
        snapshot_policy: SafetySnapshotPolicy | None = None,
        execution_lease: SQLiteExecutionLease | None = None,
        coordinator_id: str | None = None,
        lease_ttl: timedelta = timedelta(seconds=5),
        audit_store: SQLiteExecutionAudit | None = None,
    ) -> None:
        self.engine = engine
        self._breaker_state_provider = breaker_state_provider
        if state_snapshot_provider is None and (
            breaker_state_provider is None or recovery_ready_provider is None
        ):
            raise ValueError("a versioned snapshot or legacy recovery provider is required")
        self._recovery_ready_provider = recovery_ready_provider
        self._state_snapshot_provider = state_snapshot_provider
        self._snapshot_policy = snapshot_policy or SafetySnapshotPolicy()
        self._execution_lease = execution_lease
        self._coordinator_id = coordinator_id
        self._lease_ttl = lease_ttl
        self._audit_store = audit_store
        if audit_store is not None:
            if engine.ledger is None:
                raise ValueError("durable paper ledger is required when audit is enabled")
            if engine.ledger.database_path == ":memory:":
                raise ValueError("audit and paper ledger require a file-backed database")
            if getattr(audit_store, "database_path", None) != engine.ledger.database_path:
                raise ValueError("audit store and paper ledger must share one database")
        if execution_lease is not None:
            if engine.ledger is None:
                raise ValueError("durable paper ledger is required when execution lease is enabled")
            if execution_lease.database_path != engine.ledger.database_path:
                raise ValueError("execution lease and paper ledger must share one database")
            if coordinator_id is None or not coordinator_id.strip():
                raise ValueError("coordinator_id is required when execution lease is enabled")
            if lease_ttl.total_seconds() <= 0:
                raise ValueError("lease_ttl must be positive")
        self._last_breaker_version: int | None = None
        self._last_recovery_version: int | None = None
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
            lease = None
            if self._execution_lease is not None:
                lease = self._execution_lease.acquire(
                    owner_id=self._coordinator_id,
                    now=checked_at,
                    ttl=self._lease_ttl,
                )
            try:
                kill_state = (
                    self.engine.ledger.kill_switch
                    if self.engine.ledger is not None
                    else self.engine.kill_switch
                )
                snapshot_issues: tuple[str, ...] = ()
                if self._state_snapshot_provider is not None:
                    snapshot = self._state_snapshot_provider()
                    snapshot_issues = validate_execution_state_snapshot(
                        snapshot,
                        checked_at=checked_at,
                        previous_breaker_version=self._last_breaker_version,
                        previous_recovery_version=self._last_recovery_version,
                        policy=self._snapshot_policy,
                    )
                    # Invalid snapshots must not advance the monotonic-version
                    # baseline; otherwise a future/stale high version can poison
                    # later healthy snapshots and cause a permanent fail-closed loop.
                    if not snapshot_issues:
                        self._last_breaker_version = max(
                            snapshot.breaker_version, self._last_breaker_version or 0
                        )
                        self._last_recovery_version = max(
                            snapshot.recovery_version, self._last_recovery_version or 0
                        )
                    breaker_state = snapshot.breaker_state
                    recovery_ready = snapshot.recovery_ready
                else:
                    breaker_state = self._breaker_state_provider()
                    recovery_ready = self._recovery_ready_provider()
                decision = evaluate_execution_guard(
                    proposal=proposal,
                    approval=approval,
                    risk=risk,
                    breaker_state=breaker_state,
                    kill_switch_state=kill_state,
                    recovery_ready=recovery_ready,
                    checked_at=checked_at,
                )
                if snapshot_issues:
                    decision = ExecutionGuardDecision(
                        allowed=False,
                        reasons=tuple((*decision.reasons, *snapshot_issues)),
                        checked_at=decision.checked_at,
                        proposal_id=decision.proposal_id,
                        proposal_hash=decision.proposal_hash,
                    )
                self.last_decision = decision
                audit_context = {
                    "proposal_hash": proposal.digest,
                    "approval_decision": approval.decision.value,
                    "approver": approval.approver,
                    "approved_at": approval.approved_at.isoformat(),
                    "risk_allowed": risk.allowed,
                    "risk_max_planned_loss": risk.max_planned_loss,
                    "risk_estimated_loss": risk.estimated_loss,
                    "risk_quantity": risk.quantity,
                    "risk_units": risk.units,
                    "risk_reasons": list(risk.reasons),
                    "breaker_state": breaker_state.value,
                    "kill_switch_state": kill_state.value,
                    "recovery_ready": recovery_ready,
                    "snapshot_issues": list(snapshot_issues),
                    "coordinator_id": self._coordinator_id,
                }
                if not decision.allowed:
                    if self._audit_store is not None:
                        self._audit_store.append(
                            occurred_at=checked_at,
                            event_type="execution_denied",
                            proposal_id=proposal.proposal_id,
                            payload={**audit_context, "reasons": list(decision.reasons)},
                        )
                    raise ExecutionCoordinatorDenied(
                        "coordinator denied: " + "; ".join(decision.reasons)
                    )
                if kill_state is not KillSwitchState.ARMED:
                    if self._audit_store is not None:
                        self._audit_store.append(
                            occurred_at=checked_at,
                            event_type="execution_denied",
                            proposal_id=proposal.proposal_id,
                            payload={**audit_context, "reasons": ["kill switch is not armed"]},
                        )
                    raise ExecutionCoordinatorDenied("kill switch is not armed")
                if self._audit_store is not None:
                    self._audit_store.append(
                        occurred_at=checked_at,
                        event_type="execution_authorized",
                        proposal_id=proposal.proposal_id,
                        payload=audit_context,
                    )
                if lease is not None:
                    lease = self._execution_lease.renew(
                        lease=lease, now=checked_at, ttl=self._lease_ttl
                    )
                fill = self.engine.submit(
                    proposal,
                    approval,
                    checked_at,
                    risk_budget,
                    lease_owner_id=lease.owner_id if lease else None,
                    fencing_token=lease.fencing_token if lease else None,
                    audit_context=(
                        {
                            "proposal_hash": proposal.digest,
                            "instrument": proposal.instrument,
                            "side": proposal.side.value,
                            "lots": proposal.lots,
                            "lot_size": proposal.lot_size,
                            "assumed_price": proposal.entry_price,
                            "simulated": True,
                            "execution_mode": proposal.execution_mode,
                        }
                        if self._audit_store is not None
                        else None
                    ),
                )
                return fill
            finally:
                if lease is not None:
                    self._execution_lease.release(lease=lease, now=checked_at)
