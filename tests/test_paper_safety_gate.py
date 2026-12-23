from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import ApprovalDecision, ApprovalRecord, Side, TradeProposal
from akhand_arth.feed_health import assess_feed_health
from akhand_arth.market_data_circuit_breaker import MarketDataCircuitBreaker
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import PaperExecutionEngine, PaperExecutionError
from akhand_arth.paper_safety_gate import (
    PaperSafetyGate,
    PaperSafetyGateError,
    SQLiteSafetyAudit,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_proposal():
    return TradeProposal(
        proposal_id="gate-001",
        instrument="NIFTY-DEC-FUT",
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


def approval(item):
    return ApprovalRecord(
        proposal_id=item.proposal_id,
        proposal_hash=item.digest,
        decision=ApprovalDecision.YES,
        approver="operator",
        approved_at=NOW,
    )


def health(at=NOW, age=timedelta(0)):
    return assess_feed_health(
        feed_name="nse",
        last_message_at=at - age,
        last_sequence=20,
        checked_at=at,
    )


def gate(tmp_path):
    breaker = MarketDataCircuitBreaker(started_at=NOW)
    return PaperSafetyGate(
        engine=PaperExecutionEngine(),
        breaker=breaker,
        audit=SQLiteSafetyAudit(tmp_path / "audit.sqlite3"),
    ), breaker


def test_healthy_feed_and_closed_breaker_allow_approved_paper_fill(tmp_path):
    safety, _ = gate(tmp_path)
    item = make_proposal()
    fill = safety.submit(
        item,
        approval(item),
        NOW + timedelta(milliseconds=500),
        RiskBudget(2_000_000),
        health(),
    )
    assert fill.simulated
    event = safety.audit.list_events()[0]
    assert event["outcome"] == "PAPER_SUBMITTED"


def test_degraded_stale_or_open_breaker_blocks_and_audits(tmp_path):
    safety, breaker = gate(tmp_path)
    item = make_proposal()
    degraded = health(age=timedelta(seconds=3))
    breaker.observe(degraded)
    with pytest.raises(PaperSafetyGateError, match="not HEALTHY"):
        safety.submit(item, approval(item), NOW, RiskBudget(2_000_000), degraded)
    event = safety.audit.list_events()[0]
    assert event["outcome"] == "BLOCKED"
    assert event["breaker_state"] == "OPEN"


def test_stale_health_evidence_is_blocked(tmp_path):
    safety, _ = gate(tmp_path)
    item = make_proposal()
    old_health = health(at=NOW - timedelta(seconds=5))
    with pytest.raises(PaperSafetyGateError, match="stale"):
        safety.submit(
            item,
            approval(item),
            NOW,
            RiskBudget(2_000_000),
            old_health,
        )
    assert safety.audit.list_events()[0]["outcome"] == "BLOCKED"


def test_no_approval_and_over_budget_still_block_at_final_gate(tmp_path):
    safety, _ = gate(tmp_path)
    item = make_proposal()
    no = approval(item).model_copy(update={"decision": ApprovalDecision.NO})
    with pytest.raises(PaperExecutionError, match="YES"):
        safety.submit(item, no, NOW, RiskBudget(2_000_000), health())
    assert safety.audit.list_events()[0]["outcome"] == "BLOCKED"
