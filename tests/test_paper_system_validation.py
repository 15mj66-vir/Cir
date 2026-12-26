from datetime import UTC, datetime
from types import SimpleNamespace

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_continuous_monitor import PaperMonitorReport
from akhand_arth.paper_kill_switch import PaperKillSwitchController
from akhand_arth.paper_system_validation import validate_paper_system
from akhand_arth.paper_trade_approval import (
    ApprovalDecision,
    PaperTradeApprovalReceipt,
    PaperTradeApprovalRequest,
)


def evidence(tmp_path):
    accounting = PaperAccountingLedger(
        tmp_path / "account.sqlite", initial_cash=20_000
    )
    kill_switch = PaperKillSwitchController(tmp_path / "kill.sqlite")
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    request = PaperTradeApprovalRequest(
        proposal_fingerprint="fp-1",
        asset="NIFTY",
        allocation_amount=1_000,
        planned_risk_amount=5,
        request_id="request-1",
    )
    receipt = PaperTradeApprovalReceipt(
        request_id="request-1",
        proposal_fingerprint="fp-1",
        asset="NIFTY",
        decision=ApprovalDecision.YES,
        authorized=True,
        decided_at_utc="2026-12-26T09:00:00+00:00",
        reason="explicit YES",
        allocation_amount=1_000,
        planned_risk_amount=5,
    )
    audit.append(
        "proposal:request-1", "GUARDED_PROPOSAL", {"request_id": "request-1"}
    )
    audit.append("approval:request-1", "APPROVAL", {"request_id": "request-1"})
    guardian = SimpleNamespace(allowed=True)
    proposal = SimpleNamespace(
        execution_mode="paper_only",
        readiness_passed=True,
        analytics_converged=True,
        allocation=SimpleNamespace(allowed=True),
        risk_guardian_passed=True,
        risk_guardian_report=guardian,
    )
    dashboard = SimpleNamespace(
        execution_mode="paper_only",
        accounting_reconciled=True,
        risk_allowed=True,
        guardian_allowed=True,
        total_equity=20_000.0,
        current_drawdown_fraction=0.0,
    )
    monitor = PaperMonitorReport(
        monitor_id="monitor-1",
        observed_at_utc="2026-12-26T09:00:00+00:00",
        status="HEALTHY",
        previous_status=None,
        transition="INITIAL",
        alerts=(),
        total_equity=20_000,
        cash_fraction=1.0,
        capital_utilization_fraction=0.0,
        current_drawdown_fraction=0.0,
        risk_allowed=True,
        guardian_allowed=True,
        accounting_reconciled=True,
    )
    return (
        proposal, request, receipt, accounting, kill_switch, audit, dashboard, monitor
    )


def test_end_to_end_validator_passes_clean_paper_evidence(tmp_path):
    evidence_items = evidence(tmp_path)
    report = validate_paper_system(
        validation_id="validation-pass",
        validated_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        proposal=evidence_items[0],
        approval_request=evidence_items[1],
        approval_receipt=evidence_items[2],
        accounting=evidence_items[3],
        kill_switch=evidence_items[4],
        audit_trail=evidence_items[5],
        dashboard=evidence_items[6],
        monitor_report=evidence_items[7],
    )
    assert report.overall_status == "PASS"
    assert report.passed_count == 9
    assert report.failed_count == 0


def test_end_to_end_validator_blocks_mismatched_approval(tmp_path):
    evidence_items = list(evidence(tmp_path))
    evidence_items[2] = PaperTradeApprovalReceipt(
        request_id="different-request",
        proposal_fingerprint="fp-1",
        asset="NIFTY",
        decision=ApprovalDecision.YES,
        authorized=True,
        decided_at_utc="2026-12-26T09:00:00+00:00",
        reason="explicit YES",
        allocation_amount=1_000,
        planned_risk_amount=5,
    )
    report = validate_paper_system(
        validation_id="validation-block",
        validated_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        proposal=evidence_items[0],
        approval_request=evidence_items[1],
        approval_receipt=evidence_items[2],
        accounting=evidence_items[3],
        kill_switch=evidence_items[4],
        audit_trail=evidence_items[5],
        dashboard=evidence_items[6],
        monitor_report=evidence_items[7],
    )
    assert report.overall_status == "BLOCKED"
    assert any(
        item.name == "explicit_yes_approval" and not item.passed
        for item in report.checks
    )


def test_blocked_monitor_requires_latched_kill_switch(tmp_path):
    evidence_items = list(evidence(tmp_path))
    evidence_items[7] = PaperMonitorReport(
        monitor_id="monitor-blocked",
        observed_at_utc="2026-12-26T09:00:00+00:00",
        status="BLOCKED",
        previous_status="HEALTHY",
        transition="HEALTHY_TO_BLOCKED",
        alerts=("risk breach",),
        total_equity=19_000,
        cash_fraction=0.2,
        capital_utilization_fraction=0.8,
        current_drawdown_fraction=0.02,
        risk_allowed=False,
        guardian_allowed=False,
        accounting_reconciled=True,
    )
    report = validate_paper_system(
        validation_id="validation-kill-switch",
        validated_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        proposal=evidence_items[0],
        approval_request=evidence_items[1],
        approval_receipt=evidence_items[2],
        accounting=evidence_items[3],
        kill_switch=evidence_items[4],
        audit_trail=evidence_items[5],
        dashboard=evidence_items[6],
        monitor_report=evidence_items[7],
    )
    assert report.overall_status == "BLOCKED"
    assert any(
        item.name == "kill_switch_alignment" and not item.passed
        for item in report.checks
    )
