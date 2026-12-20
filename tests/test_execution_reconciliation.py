import sqlite3
from datetime import UTC, datetime, timedelta

from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    RiskDecision,
    Side,
    TradeProposal,
)
from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    RiskDecision,
    Side,
    TradeProposal,
)
from akhand_arth.execution_audit import SQLiteExecutionAudit
from akhand_arth.execution_coordinator import PaperExecutionCoordinator
from akhand_arth.execution_reconciliation import reconcile_paper_execution
from akhand_arth.market_data_circuit_breaker import BreakerState
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import PaperExecutionEngine, SQLitePaperLedger


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_proposal():
    return TradeProposal(
        proposal_id="reconcile-001",
        instrument="NIFTY-FUT",
        side=Side.BUY,
        entry_price=25000,
        stop_price=24900,
        lots=1,
        lot_size=25,
        estimated_loss=2500,
        strategy="reconciliation-test",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
        execution_mode="paper",
    )


def submit_audited_fill(database):
    audit = SQLiteExecutionAudit(database)
    ledger = SQLitePaperLedger(database)
    item = make_proposal()
    approval = ApprovalRecord(
        proposal_id=item.proposal_id,
        proposal_hash=item.digest,
        decision=ApprovalDecision.YES,
        approver="operator",
        approved_at=NOW,
    )
    risk = RiskDecision(
        allowed=True,
        max_planned_loss=9000,
        estimated_loss=2500,
        quantity=1,
        units=25,
        reasons=[],
    )
    coordinator = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        audit_store=audit,
    )
    coordinator.submit(
        proposal=item,
        approval=approval,
        risk=risk,
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    return ledger, audit


def test_reconciliation_accepts_matching_atomic_paper_fill(tmp_path):
    ledger, audit = submit_audited_fill(tmp_path / "shared.sqlite3")
    report = reconcile_paper_execution(ledger=ledger, audit=audit)
    assert report.consistent
    assert report.ledger_fill_count == 1
    assert report.audited_fill_count == 1
    assert report.issues == ()


def test_reconciliation_detects_ledger_fill_without_audit_event(tmp_path):
    database = tmp_path / "missing-audit.sqlite3"
    ledger, audit = submit_audited_fill(database)
    with sqlite3.connect(database) as db:
        db.execute(
            "DELETE FROM execution_audit_events "
            "WHERE event_type='paper_fill_recorded'"
        )
    report = reconcile_paper_execution(ledger=ledger, audit=audit)
    assert not report.consistent
    assert any("has no audit event" in issue for issue in report.issues)


def test_reconciliation_detects_audit_hash_tampering(tmp_path):
    database = tmp_path / "tampered-audit.sqlite3"
    ledger, audit = submit_audited_fill(database)
    with sqlite3.connect(database) as db:
        db.execute(
            "UPDATE execution_audit_events SET payload_json='{}' "
            "WHERE event_type='paper_fill_recorded'"
        )
    report = reconcile_paper_execution(ledger=ledger, audit=audit)
    assert not report.consistent
    assert "audit hash-chain integrity verification failed" in report.issues


def test_reconciliation_detects_database_path_mismatch(tmp_path):
    ledger = SQLitePaperLedger(tmp_path / "ledger.sqlite3")
    audit = SQLiteExecutionAudit(tmp_path / "audit.sqlite3")
    report = reconcile_paper_execution(ledger=ledger, audit=audit)
    assert not report.consistent
    assert "ledger and audit stores do not share the same database path" in report.issues
