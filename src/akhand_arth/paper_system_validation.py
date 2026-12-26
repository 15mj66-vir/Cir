"""End-to-end fail-closed validation for the paper trading system.

The validator inspects already-produced evidence. It does not fetch market data,
create proposals, approve trades, mutate positions, or submit orders.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from .paper_accounting import PaperAccountingLedger
from .paper_audit import PaperAuditTrail
from .paper_continuous_monitor import PaperMonitorReport
from .paper_kill_switch import PaperKillSwitchController
from .paper_performance import PaperPerformanceReport
from .paper_risk_dashboard import PaperPortfolioRiskDashboard
from .paper_trade_approval import (
    PaperTradeApprovalReceipt,
    PaperTradeApprovalRequest,
)
from .portfolio_allocation_gate import GatedCapitalAllocation


@dataclass(frozen=True)
class PaperValidationCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class PaperSystemValidationReport:
    validation_id: str
    validated_at_utc: str
    overall_status: str
    checks: tuple[PaperValidationCheck, ...]
    passed_count: int
    failed_count: int
    accounting_event_count: int
    audit_event_count: int
    execution_mode: str = "paper_only"


def validate_paper_system(
    *,
    validation_id: str,
    validated_at: datetime,
    proposal: GatedCapitalAllocation,
    approval_request: PaperTradeApprovalRequest,
    approval_receipt: PaperTradeApprovalReceipt,
    accounting: PaperAccountingLedger,
    kill_switch: PaperKillSwitchController,
    audit_trail: PaperAuditTrail,
    dashboard: PaperPortfolioRiskDashboard,
    monitor_report: PaperMonitorReport,
    performance: PaperPerformanceReport | None = None,
) -> PaperSystemValidationReport:
    """Validate the integrated paper-only workflow from supplied evidence."""
    if not validation_id.strip():
        raise ValueError("validation ID cannot be blank")
    if validated_at.tzinfo is None or validated_at.utcoffset() is None:
        raise ValueError("validation timestamp must be timezone-aware")

    checks: list[PaperValidationCheck] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append(PaperValidationCheck(name, bool(passed), detail))

    proposal_ready = (
        proposal.execution_mode == "paper_only"
        and proposal.readiness_passed
        and proposal.analytics_converged
        and proposal.allocation.allowed
        and proposal.risk_guardian_passed
        and proposal.risk_guardian_report is not None
        and proposal.risk_guardian_report.allowed
    )
    add(
        "historical_data_and_allocation",
        proposal_ready,
        "Readiness, analytics convergence, primary allocation and Guardian "
        "must all pass in paper-only mode.",
    )

    request_matches = (
        approval_request.request_id == approval_receipt.request_id
        and approval_request.proposal_fingerprint == approval_receipt.proposal_fingerprint
        and approval_request.asset == approval_receipt.asset
        and math.isclose(
            approval_request.allocation_amount,
            approval_receipt.allocation_amount,
            rel_tol=1e-9,
            abs_tol=1e-9,
        )
        and math.isclose(
            approval_request.planned_risk_amount,
            approval_receipt.planned_risk_amount,
            rel_tol=1e-9,
            abs_tol=1e-9,
        )
        and approval_receipt.execution_mode == "paper_only"
        and not approval_receipt.executed
        and approval_receipt.authorized
        and approval_receipt.decision.value == "YES"
    )
    add(
        "explicit_yes_approval",
        request_matches,
        "Receipt must be an unused paper-only YES bound to the exact request.",
    )

    reconciliation = accounting.reconcile()
    add(
        "cash_and_fifo_accounting",
        reconciliation.reconciled,
        "; ".join(reconciliation.errors) if reconciliation.errors else
        f"{reconciliation.event_count} accounting events reconciled.",
    )

    dashboard_ok = (
        dashboard.execution_mode == "paper_only"
        and dashboard.accounting_reconciled
        and dashboard.risk_allowed
        and dashboard.guardian_allowed
        and math.isfinite(dashboard.total_equity)
        and dashboard.total_equity > 0
        and math.isfinite(dashboard.current_drawdown_fraction)
    )
    add(
        "risk_dashboard",
        dashboard_ok,
        "Dashboard must be paper-only, reconciled, and clear both risk gates.",
    )

    monitor_ok = (
        monitor_report.execution_mode == "paper_only"
        and monitor_report.status == "HEALTHY"
        and monitor_report.accounting_reconciled
        and monitor_report.risk_allowed
        and monitor_report.guardian_allowed
    )
    add(
        "continuous_monitor",
        monitor_ok,
        f"Monitor status is {monitor_report.status}; HEALTHY is required.",
    )

    switch_state = kill_switch.state
    switch_ok = (
        switch_state in ("ARMED", "BLOCKED")
        and not (
            monitor_report.status == "BLOCKED" and switch_state != "BLOCKED"
        )
    )
    add(
        "kill_switch_alignment",
        switch_ok,
        f"Kill switch is {switch_state}; it must agree with monitor state.",
    )

    audit = audit_trail.verify()
    add(
        "audit_hash_chain",
        audit.valid,
        "; ".join(audit.errors) if audit.errors else
        f"{audit.event_count} hash-chained audit events verified.",
    )
    linked_audit = (
        audit_trail.has_event(
            f"proposal:{approval_request.request_id}", "GUARDED_PROPOSAL"
        )
        and audit_trail.has_event(
            f"approval:{approval_receipt.request_id}", "APPROVAL"
        )
    )
    add(
        "proposal_and_approval_audit_linkage",
        linked_audit,
        "The exact proposal and approval receipt must both be present in the "
        "verified audit journal.",
    )

    performance_ok = performance is None or (
        math.isfinite(performance.total_return_fraction)
        and math.isfinite(performance.max_drawdown_fraction)
        and performance.observation_count >= 0
        and performance.closed_trade_count >= 0
    )
    add(
        "performance_metrics",
        performance_ok,
        "Optional performance metrics must be finite and structurally valid.",
    )

    passed = sum(item.passed for item in checks)
    failed = len(checks) - passed
    return PaperSystemValidationReport(
        validation_id=validation_id,
        validated_at_utc=validated_at.isoformat(),
        overall_status="PASS" if failed == 0 else "BLOCKED",
        checks=tuple(checks),
        passed_count=passed,
        failed_count=failed,
        accounting_event_count=reconciliation.event_count,
        audit_event_count=audit.event_count,
    )
