from datetime import UTC, datetime, timedelta

from akhand_arth.approval_gate import PaperApprovalGate
from akhand_arth.audit import AuditLog
from akhand_arth.contracts import ApprovalDecision, RiskDecision, Side, TradeProposal

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def test_approval_gate_writes_hash_chained_persistent_audit(tmp_path):
    path = tmp_path / "approval-audit.jsonl"
    audit = AuditLog(path)
    gate = PaperApprovalGate(clock=lambda: NOW, audit_log=audit)
    proposal = TradeProposal(
        proposal_id="audit-proposal-1",
        instrument="CRUDEOIL-MCX",
        side=Side.BUY,
        entry_price=6000,
        stop_price=5980,
        lots=1,
        lot_size=100,
        estimated_loss=2500,
        strategy="range-breakout",
        strategy_version="1.0",
        expires_at=NOW + timedelta(minutes=2),
    )
    risk = RiskDecision(
        allowed=True,
        max_planned_loss=10_000,
        estimated_loss=2_500,
        quantity=1,
        units=100,
    )

    record = gate.decide(
        proposal, ApprovalDecision.YES, approver="operator-1", risk=risk
    )

    assert gate.is_approved_for_paper(proposal, record)
    assert audit.verify()
    assert len(audit.entries) == 1
    entry = audit.entries[0]
    assert entry["action"] == "paper_approval_decided"
    assert entry["entity"] == proposal.proposal_id
    assert entry["actor"] == "operator-1"
    assert entry["detail"]["proposal_hash"] == proposal.digest
    assert entry["detail"]["decision"] == "yes"

    restored = AuditLog(path)
    assert restored.verify()
    assert restored.entries == audit.entries


def test_failed_audit_write_does_not_record_approval():
    class BrokenAudit:
        def record(self, **_):
            raise OSError("disk unavailable")

    gate = PaperApprovalGate(clock=lambda: NOW, audit_log=BrokenAudit())
    proposal = TradeProposal(
        proposal_id="audit-failure-1",
        instrument="NIFTY",
        side=Side.BUY,
        entry_price=100,
        stop_price=95,
        lots=1,
        lot_size=1,
        estimated_loss=300,
        strategy="test",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
    )
    risk = RiskDecision(
        allowed=True, max_planned_loss=10_000, estimated_loss=300, quantity=1, units=1
    )

    try:
        gate.decide(proposal, ApprovalDecision.YES, approver="operator", risk=risk)
    except OSError:
        pass
    else:
        raise AssertionError("audit failure must stop approval recording")

    assert gate.get_decision(proposal.proposal_id) is None
