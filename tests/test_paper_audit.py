from datetime import UTC, datetime

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_execution import PaperSimulatedFill
from akhand_arth.paper_trade_approval import (
    ApprovalDecision,
    PaperTradeApprovalReceipt,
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


def test_audit_trail_records_approval_fill_and_accounting_reconciliation(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    audit.record_approval(receipt())
    audit.record_fill(fill())
    ledger.record_buy(fill())
    audit.record_accounting_reconciliation(
        reconciliation_id="recon-1", ledger=ledger
    )

    result = PaperAuditTrail(tmp_path / "audit.sqlite").verify()
    assert result.valid
    assert result.event_count == 3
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
    audit.record_approval(receipt())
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
    audit.record_approval(receipt())
    with pytest.raises(ValueError, match="duplicate audit"):
        audit.record_approval(receipt())


def test_fill_requires_matching_prior_yes_receipt(tmp_path):
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    with pytest.raises(ValueError, match="no prior audited approval"):
        audit.record_fill(fill())

    audit.record_approval(receipt())
    mismatched = fill()
    object.__setattr__(mismatched, "proposal_fingerprint", "stale-fingerprint")
    with pytest.raises(ValueError, match="does not match"):
        audit.record_fill(mismatched)
