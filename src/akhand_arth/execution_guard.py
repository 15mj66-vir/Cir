"""Unified fail-closed decision gate for paper execution."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from akhand_arth.contracts import ApprovalRecord, RiskDecision, TradeProposal
from akhand_arth.market_data_circuit_breaker import BreakerState
from akhand_arth.paper_execution import KillSwitchState


@dataclass(frozen=True)
class ExecutionGuardDecision:
    allowed: bool
    reasons: tuple[str, ...]
    checked_at: datetime
    proposal_id: str
    proposal_hash: str


def evaluate_execution_guard(
    *,
    proposal: TradeProposal,
    approval: ApprovalRecord,
    risk: RiskDecision,
    breaker_state: BreakerState,
    kill_switch_state: KillSwitchState,
    recovery_ready: bool,
    checked_at: datetime,
) -> ExecutionGuardDecision:
    """Evaluate independent controls; any missing/failed control denies paper execution."""
    if checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise ValueError("checked_at must be timezone-aware")
    reasons: list[str] = []
    if proposal.execution_mode != "paper":
        reasons.append("execution mode is not paper")
    if not risk.allowed:
        reasons.extend(risk.reasons or ["risk decision denied"])
    if risk.quantity != proposal.lots:
        reasons.append("risk-approved lot quantity does not match proposal")
    if risk.estimated_loss <= 0 or risk.estimated_loss > proposal.estimated_loss:
        reasons.append("risk decision loss is invalid or exceeds approved proposal loss")
    if proposal.estimated_loss > risk.max_planned_loss:
        reasons.append("proposal loss exceeds risk decision maximum")
    if approval.proposal_id != proposal.proposal_id:
        reasons.append("approval proposal id mismatch")
    if approval.proposal_hash != proposal.digest:
        reasons.append("approval proposal hash mismatch")
    if approval.approved_at > checked_at or approval.approved_at >= proposal.expires_at:
        reasons.append("approval timestamp is invalid or expired")
    if checked_at >= proposal.expires_at:
        reasons.append("proposal has expired")
    if approval.decision.value != "yes":
        reasons.append("explicit YES approval is required")
    if breaker_state is not BreakerState.CLOSED:
        reasons.append("market-data circuit breaker is OPEN")
    if kill_switch_state is not KillSwitchState.ARMED:
        reasons.append("kill switch is TRIPPED")
    if not recovery_ready:
        reasons.append("durable recovery consistency is not ready")
    return ExecutionGuardDecision(
        allowed=not reasons,
        reasons=tuple(dict.fromkeys(reasons)),
        checked_at=checked_at,
        proposal_id=proposal.proposal_id,
        proposal_hash=proposal.digest,
    )

def submit_with_execution_guard(
    *,
    engine,
    proposal: TradeProposal,
    approval: ApprovalRecord,
    risk: RiskDecision,
    breaker_state: BreakerState,
    recovery_ready: bool,
    checked_at: datetime,
    risk_budget,
):
    """Run the unified guard immediately before the existing atomic paper submit."""
    from akhand_arth.paper_execution import KillSwitchState

    kill_state = (
        engine.ledger.kill_switch
        if engine.ledger is not None
        else engine.kill_switch
    )
    decision = evaluate_execution_guard(
        proposal=proposal,
        approval=approval,
        risk=risk,
        breaker_state=breaker_state,
        kill_switch_state=kill_state,
        recovery_ready=recovery_ready,
        checked_at=checked_at,
    )
    if not decision.allowed:
        raise PermissionError("execution guard denied: " + "; ".join(decision.reasons))
    if kill_state is not KillSwitchState.ARMED:
        raise PermissionError("kill switch is not armed")
    return engine.submit(proposal, approval, checked_at, risk_budget)
