from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_execution import PaperSimulatedFill
from akhand_arth.paper_performance import (
    EquityObservation,
    calculate_paper_performance,
)
from akhand_arth.paper_trade_approval import (
    ApprovalDecision,
    PaperTradeApprovalReceipt,
    PaperTradeApprovalRequest,
)


def receipt():
    return PaperTradeApprovalReceipt(
        request_id="request-1",
        proposal_fingerprint="fingerprint-1",
        asset="NIFTY",
        decision=ApprovalDecision.YES,
        authorized=True,
        decided_at_utc="2026-12-26T10:00:00+00:00",
        reason="explicit YES",
        allocation_amount=50_000,
        planned_risk_amount=250,
    )


def fill():
    return PaperSimulatedFill(
        fill_id="fill-1",
        approval_request_id="request-1",
        proposal_fingerprint="fingerprint-1",
        asset="NIFTY",
        quantity=10,
        reference_price=100,
        fill_price=101,
        notional=1_010,
        slippage_cost=10,
        brokerage=5,
        other_costs=0,
        total_costs=15,
        planned_risk_including_costs=265,
        filled_at_utc="2026-12-26T10:01:00+00:00",
    )


def record_guarded_approval(audit, item):
    allocation_item = SimpleNamespace(
        allocation_amount=item.allocation_amount,
        planned_risk_amount=item.planned_risk_amount,
    )
    guardian = SimpleNamespace(
        allowed=True,
        vetoes=(),
        warnings=("sector concentration checked",),
        scaling_factors={"NIFTY": 1.0},
        sector_weights={"Index": 0.25},
        correlated_clusters=(),
    )
    proposal = SimpleNamespace(
        execution_mode="paper_only",
        approval_required=True,
        allocation=SimpleNamespace(
            allowed=True,
            capital=100_000,
            allocations={item.asset: allocation_item},
        ),
        risk_guardian_passed=True,
        risk_guardian_report=guardian,
        reconciliation_report_ids={item.asset: "report-1"},
        dataset_batch_ids={item.asset: ("batch-1",)},
        reconciliation_lineage={
            item.asset: {
                "report_id": "report-1",
                "instrument_id": "NIFTY-ID",
                "interval_seconds": 60,
                "matched_timestamps_sha256": "timestamp-hash",
            }
        },
    )
    request = PaperTradeApprovalRequest(
        proposal_fingerprint=item.proposal_fingerprint,
        asset=item.asset,
        allocation_amount=item.allocation_amount,
        planned_risk_amount=item.planned_risk_amount,
        request_id=item.request_id,
    )
    audit.record_guarded_proposal(proposal, request)
    return audit.record_approval(item)


def test_audit_trail_records_approval_fill_and_accounting_reconciliation(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    record_guarded_approval(audit, receipt())
    with audit._connect() as db:
        proposal_event = db.execute(
            "SELECT payload_json FROM paper_audit_events WHERE event_type = 'GUARDED_PROPOSAL'"
        ).fetchone()
    import json

    assert json.loads(proposal_event["payload_json"])["reconciliation_lineage"]["NIFTY"][
        "matched_timestamps_sha256"
    ] == "timestamp-hash"
    audit.record_fill(fill())
    ledger.record_buy(fill())
    audit.record_accounting_reconciliation(
        reconciliation_id="recon-1", ledger=ledger
    )
    audit.record_daily_performance_reconciliation(
        reconciliation_id="daily-1", ledger=ledger
    )

    result = PaperAuditTrail(tmp_path / "audit.sqlite").verify()
    assert result.valid
    assert result.event_count == 5
    assert len(result.last_hash) == 64


def test_audit_trail_rejects_failed_accounting_reconciliation(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    import sqlite3

    with sqlite3.connect(tmp_path / "account.sqlite") as db:
        db.execute("UPDATE paper_account SET cash_balance = cash_balance - 1")
    with pytest.raises(ValueError, match="reconciliation failed"):
        audit.record_accounting_reconciliation(
            reconciliation_id="bad-recon", ledger=ledger
        )


def test_audit_trail_rejects_live_fill(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    live = fill()
    object.__setattr__(live, "execution_mode", "live")
    with pytest.raises(ValueError, match="live fills"):
        audit.record_fill(live)


def test_audit_trail_detects_payload_tampering(tmp_path):
    path = tmp_path / "audit.sqlite"
    audit = PaperAuditTrail(path)
    record_guarded_approval(audit, receipt())
    import sqlite3

    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE paper_audit_events SET payload_json = ? WHERE event_id = ?",
            ('{"authorized":false}', "approval:request-1"),
        )
    result = PaperAuditTrail(path).verify()
    assert not result.valid
    assert any("event hash mismatch" in error for error in result.errors)


def test_audit_trail_rejects_duplicate_event(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    record_guarded_approval(audit, receipt())
    with pytest.raises(ValueError, match="duplicate audit"):
        audit.record_approval(receipt())


def test_fill_requires_matching_prior_yes_receipt(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    with pytest.raises(ValueError, match="no prior audited approval"):
        audit.record_fill(fill())

    record_guarded_approval(audit, receipt())
    mismatched = fill()
    object.__setattr__(mismatched, "proposal_fingerprint", "stale-fingerprint")
    with pytest.raises(ValueError, match="does not match"):
        audit.record_fill(mismatched)


def test_guarded_proposal_audit_rejects_mismatched_request(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    item = receipt()
    allocation_item = SimpleNamespace(
        allocation_amount=item.allocation_amount + 1,
        planned_risk_amount=item.planned_risk_amount,
    )
    guardian = SimpleNamespace(
        allowed=True,
        vetoes=(),
        warnings=(),
        scaling_factors={"NIFTY": 1.0},
        sector_weights={"Index": 0.5},
        correlated_clusters=(),
    )
    proposal = SimpleNamespace(
        execution_mode="paper_only",
        approval_required=True,
        allocation=SimpleNamespace(
            allowed=True,
            capital=100_000,
            allocations={"NIFTY": allocation_item},
        ),
        risk_guardian_passed=True,
        risk_guardian_report=guardian,
        reconciliation_report_ids={"NIFTY": "report-1"},
        dataset_batch_ids={"NIFTY": ("batch-1",)},
        reconciliation_lineage={"NIFTY": {"matched_timestamps_sha256": "abc"}},
    )
    request = PaperTradeApprovalRequest(
        proposal_fingerprint=item.proposal_fingerprint,
        asset=item.asset,
        allocation_amount=item.allocation_amount,
        planned_risk_amount=item.planned_risk_amount,
        request_id=item.request_id,
    )
    with pytest.raises(ValueError, match="does not match guarded allocation"):
        audit.record_guarded_proposal(proposal, request)


def test_audit_records_portfolio_risk_adjusted_performance(tmp_path):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    report = calculate_paper_performance(
        initial_equity=100_000,
        equity_curve=(
            EquityObservation(start, 100_000),
            EquityObservation(start + timedelta(days=1), 101_000),
            EquityObservation(start + timedelta(days=2), 99_000),
            EquityObservation(start + timedelta(days=3), 103_000),
        ),
        closed_trade_pnls=(500, -200, 300),
    )
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    audit.record_performance_report(report_id="perf-1", report=report)
    verification = audit.verify()
    assert verification.valid
    assert verification.event_count == 1
