"""Fail-closed recovery gate for paper execution after process restart."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from akhand_arth.execution_reconciliation import ExecutionReconciliationReport
from akhand_arth.paper_execution import KillSwitchState


@dataclass(frozen=True)
class RecoveryDecision:
    """A recovery assessment; it never submits, retries, or repairs an order."""

    may_resume_paper_workflow: bool
    assessed_at: datetime
    reasons: tuple[str, ...]


def assess_paper_recovery(
    *,
    reconciliation: ExecutionReconciliationReport,
    kill_switch_state: KillSwitchState,
    checkpoint_valid: bool,
    operator_approved: bool,
    assessed_at: datetime,
) -> RecoveryDecision:
    """Permit workflow resumption only when every explicit safety gate passes."""
    reasons: list[str] = []
    if assessed_at.tzinfo is None:
        reasons.append("recovery assessment timestamp must be timezone-aware")
    if not reconciliation.consistent:
        reasons.append("ledger and audit reconciliation is inconsistent")
    if kill_switch_state is not KillSwitchState.ARMED:
        reasons.append("kill switch is not armed")
    if not checkpoint_valid:
        reasons.append("recovery checkpoint is invalid or unavailable")
    if not operator_approved:
        reasons.append("explicit operator recovery approval is required")
    return RecoveryDecision(
        may_resume_paper_workflow=not reasons,
        assessed_at=assessed_at,
        reasons=tuple(reasons),
    )
