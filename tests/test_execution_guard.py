from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    RiskDecision,
    Side,
    TradeProposal,
)
from akhand_arth.execution_guard import (
    evaluate_execution_guard,
    submit_with_execution_guard,
)
from akhand_arth.market_data_circuit_breaker import BreakerState
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import (
    KillSwitchState,
    PaperExecutionEngine,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_proposal():
    return TradeProposal(
        proposal_id="guarded-001",
        instrument="NIFTY-FUT",
        side=Side.BUY,
        entry_price=25000,
        stop_price=24900,
        lots=1,
        lot_size=25,
        estimated_loss=2500,
        strategy="test",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
        execution_mode="paper",
    )


def make_approval(proposal, decision=ApprovalDecision.YES):
    return ApprovalRecord(
        proposal_id=proposal.proposal_id,
        proposal_hash=proposal.digest,
        decision=decision,
        approver="operator",
        approved_at=NOW,
    )


def make_risk(**overrides):
    values = dict(
        allowed=True,
        max_planned_loss=9000,
        estimated_loss=2500,
        quantity=1,
        units=25,
        reasons=[],
    )
    values.update(overrides)
    return RiskDecision(**values)


def test_unified_guard_allows_only_when_all_controls_are_clear():
    proposal = make_proposal()
    decision = evaluate_execution_guard(
        proposal=proposal,
        approval=make_approval(proposal),
        risk=make_risk(),
        breaker_state=BreakerState.CLOSED,
        kill_switch_state=KillSwitchState.ARMED,
        recovery_ready=True,
        checked_at=NOW + timedelta(seconds=1),
    )
    assert decision.allowed
    assert decision.reasons == ()


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"risk": make_risk(allowed=False, reasons=["risk veto"])}, "risk veto"),
        ({"risk": make_risk(quantity=2)}, "quantity does not match"),
        ({"breaker_state": BreakerState.OPEN}, "breaker is OPEN"),
        ({"kill_switch_state": KillSwitchState.TRIPPED}, "kill switch is TRIPPED"),
        ({"recovery_ready": False}, "recovery consistency is not ready"),
    ],
)
def test_unified_guard_denies_any_failed_control(overrides, expected):
    proposal = make_proposal()
    values = dict(
        proposal=proposal,
        approval=make_approval(proposal),
        risk=make_risk(),
        breaker_state=BreakerState.CLOSED,
        kill_switch_state=KillSwitchState.ARMED,
        recovery_ready=True,
        checked_at=NOW + timedelta(seconds=1),
    )
    values.update(overrides)
    decision = evaluate_execution_guard(**values)
    assert not decision.allowed
    assert any(expected in reason for reason in decision.reasons)


def test_unified_guard_requires_human_yes():
    proposal = make_proposal()
    decision = evaluate_execution_guard(
        proposal=proposal,
        approval=make_approval(proposal, ApprovalDecision.NO),
        risk=make_risk(),
        breaker_state=BreakerState.CLOSED,
        kill_switch_state=KillSwitchState.ARMED,
        recovery_ready=True,
        checked_at=NOW + timedelta(seconds=1),
    )
    assert not decision.allowed
    assert any("YES" in reason for reason in decision.reasons)


def test_guarded_submit_creates_paper_fill_only_when_all_controls_pass():
    proposal = make_proposal()
    engine = PaperExecutionEngine()
    fill = submit_with_execution_guard(
        engine=engine,
        proposal=proposal,
        approval=make_approval(proposal),
        risk=make_risk(),
        breaker_state=BreakerState.CLOSED,
        recovery_ready=True,
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert fill.execution_mode == "paper"
    assert len(engine.fills) == 1


def test_guarded_submit_never_fills_after_recovery_veto():
    proposal = make_proposal()
    engine = PaperExecutionEngine()
    with pytest.raises(PermissionError, match="recovery consistency"):
        submit_with_execution_guard(
            engine=engine,
            proposal=proposal,
            approval=make_approval(proposal),
            risk=make_risk(),
            breaker_state=BreakerState.CLOSED,
            recovery_ready=False,
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert engine.fills == []
