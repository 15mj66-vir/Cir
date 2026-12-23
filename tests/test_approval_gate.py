from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.approval_gate import ApprovalGateError, PaperApprovalGate
from akhand_arth.contracts import (
    ApprovalDecision,
    RiskDecision,
    Side,
    TradeProposal,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def proposal(**overrides):
    values = {
        "proposal_id": "proposal-001",
        "instrument": "NIFTY-DEC-FUT",
        "side": Side.BUY,
        "entry_price": 100.0,
        "stop_price": 95.0,
        "lots": 2,
        "lot_size": 30,
        "estimated_loss": 300.0,
        "strategy": "test-breakout",
        "strategy_version": "1.0.0",
        "expires_at": NOW + timedelta(minutes=2),
        "execution_mode": "paper",
    }
    values.update(overrides)
    return TradeProposal(**values)


def allowed_risk():
    return RiskDecision(
        allowed=True,
        max_planned_loss=10_000,
        estimated_loss=300,
        quantity=2,
        units=60,
    )


def test_yes_decision_is_bound_to_exact_paper_proposal():
    gate = PaperApprovalGate(clock=lambda: NOW)
    item = proposal()
    record = gate.decide(
        item, ApprovalDecision.YES, approver="human-operator", risk=allowed_risk()
    )
    assert gate.is_approved_for_paper(item, record)
    changed = proposal(entry_price=101.0)
    assert not gate.is_approved_for_paper(changed, record)


def test_no_decision_is_recorded_but_never_authorizes_paper_execution():
    gate = PaperApprovalGate(clock=lambda: NOW)
    item = proposal()
    record = gate.decide(
        item,
        ApprovalDecision.NO,
        approver="human-operator",
        risk=RiskDecision(
            allowed=False, max_planned_loss=10_000, estimated_loss=0, quantity=0
        ),
    )
    assert not gate.is_approved_for_paper(item, record)
    assert gate.get_decision(item.proposal_id) == record


def test_yes_is_denied_when_risk_engine_rejects():
    gate = PaperApprovalGate(clock=lambda: NOW)
    with pytest.raises(ApprovalGateError, match="risk engine denied"):
        gate.decide(
            proposal(),
            ApprovalDecision.YES,
            approver="human-operator",
            risk=RiskDecision(
                allowed=False, max_planned_loss=10_000, estimated_loss=0, quantity=0
            ),
        )


def test_yes_is_denied_when_lot_quantity_does_not_match_risk_result():
    gate = PaperApprovalGate(clock=lambda: NOW)
    with pytest.raises(ApprovalGateError, match="quantity"):
        gate.decide(
            proposal(lots=3),
            ApprovalDecision.YES,
            approver="human-operator",
            risk=allowed_risk(),
        )


def test_proposal_decision_is_single_use_and_cannot_be_replayed():
    gate = PaperApprovalGate(clock=lambda: NOW)
    item = proposal()
    gate.decide(
        item, ApprovalDecision.NO, approver="human-operator", risk=allowed_risk()
    )
    with pytest.raises(ApprovalGateError, match="final decision"):
        gate.decide(
            item, ApprovalDecision.YES, approver="human-operator", risk=allowed_risk()
        )


def test_expired_proposal_is_rejected():
    gate = PaperApprovalGate(clock=lambda: NOW)
    with pytest.raises(ApprovalGateError, match="expired"):
        gate.decide(
            proposal(expires_at=NOW),
            ApprovalDecision.YES,
            approver="human-operator",
            risk=allowed_risk(),
        )


def test_blank_approver_is_rejected():
    gate = PaperApprovalGate(clock=lambda: NOW)
    with pytest.raises(ApprovalGateError, match="identity"):
        gate.decide(
            proposal(),
            ApprovalDecision.YES,
            approver="  ",
            risk=allowed_risk(),
        )


def test_risk_budget_and_estimated_loss_are_enforced():
    gate = PaperApprovalGate(clock=lambda: NOW)
    with pytest.raises(ApprovalGateError, match="planned-risk"):
        gate.decide(
            proposal(estimated_loss=10_001),
            ApprovalDecision.YES,
            approver="human-operator",
            risk=allowed_risk(),
        )


def test_clock_must_be_timezone_aware():
    gate = PaperApprovalGate(clock=lambda: datetime(2026, 12, 20, 10, 0))
    with pytest.raises(ApprovalGateError, match="aware"):
        gate.decide(
            proposal(),
            ApprovalDecision.YES,
            approver="human-operator",
            risk=allowed_risk(),
        )


def test_expired_approval_no_longer_valid_for_paper():
    current = [NOW]
    gate = PaperApprovalGate(clock=lambda: current[0])
    item = proposal()
    record = gate.decide(
        item, ApprovalDecision.YES, approver="human-operator", risk=allowed_risk()
    )
    current[0] = NOW + timedelta(minutes=3)
    assert not gate.is_approved_for_paper(item, record)
