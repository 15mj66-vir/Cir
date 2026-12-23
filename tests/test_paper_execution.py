from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    Side,
    TradeProposal,
)
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import (
    KillSwitchState,
    PaperExecutionEngine,
    PaperExecutionError,
    SQLitePaperLedger,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def proposal(**overrides):
    values = dict(
        proposal_id="paper-001",
        instrument="NIFTY-DEC-FUT",
        side=Side.BUY,
        entry_price=25000,
        stop_price=24900,
        lots=1,
        lot_size=25,
        estimated_loss=2500,
        strategy="breakout-retest",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
        execution_mode="paper",
    )
    values.update(overrides)
    return TradeProposal(**values)


def approval_for(item, decision=ApprovalDecision.YES, **overrides):
    values = dict(
        proposal_id=item.proposal_id,
        proposal_hash=item.digest,
        decision=decision,
        approver="human-operator",
        approved_at=NOW,
    )
    values.update(overrides)
    return ApprovalRecord(**values)


def test_yes_approval_creates_only_a_simulated_paper_fill():
    engine, item = PaperExecutionEngine(), proposal()
    fill = engine.submit(
        item, approval_for(item), NOW + timedelta(seconds=1), RiskBudget(2_000_000)
    )
    assert fill.execution_mode == "paper" and fill.simulated is True
    assert fill.assumed_price == item.entry_price and len(engine.fills) == 1


def test_no_approval_rejected():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="YES"):
        PaperExecutionEngine().submit(
            item, approval_for(item, ApprovalDecision.NO), NOW, RiskBudget(2_000_000)
        )


def test_changed_proposal_hash_rejected():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="hash mismatch"):
        PaperExecutionEngine().submit(
            proposal(entry_price=25010), approval_for(item), NOW, RiskBudget(2_000_000)
        )


def test_expired_proposal_rejected():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="expired"):
        PaperExecutionEngine().submit(
            item, approval_for(item), item.expires_at, RiskBudget(2_000_000)
        )


def test_kill_switch_blocks_and_requires_operator_confirmation_to_reset():
    engine, item = PaperExecutionEngine(), proposal()
    engine.trip_kill_switch()
    with pytest.raises(PaperExecutionError, match="kill switch"):
        engine.submit(item, approval_for(item), NOW, RiskBudget(2_000_000))
    with pytest.raises(PaperExecutionError, match="confirmation"):
        engine.reset_kill_switch(operator_confirmed=False)
    engine.reset_kill_switch(operator_confirmed=True)
    assert engine.kill_switch is KillSwitchState.ARMED


def test_duplicate_proposal_cannot_execute_twice():
    engine, item = PaperExecutionEngine(), proposal()
    approval = approval_for(item)
    engine.submit(item, approval, NOW + timedelta(seconds=1), RiskBudget(2_000_000))
    with pytest.raises(PaperExecutionError, match="already been consumed"):
        engine.submit(item, approval, NOW + timedelta(seconds=2), RiskBudget(2_000_000))


def test_approval_for_another_proposal_rejected():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="proposal_id mismatch"):
        PaperExecutionEngine().submit(
            item,
            approval_for(proposal(proposal_id="other")),
            NOW,
            RiskBudget(2_000_000),
        )


def test_paper_engine_rejects_non_paper_mode():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="only paper"):
        PaperExecutionEngine().submit(
            item.model_copy(update={"execution_mode": "live"}),
            approval_for(item),
            NOW,
            RiskBudget(2_000_000),
        )


def test_naive_now_timestamp_rejected():
    item = proposal()
    with pytest.raises(PaperExecutionError, match="timezone-aware"):
        PaperExecutionEngine().submit(
            item,
            approval_for(item),
            datetime(2026, 12, 20, 12, 0),
            RiskBudget(2_000_000),
        )


def test_proposal_loss_above_half_percent_budget_is_rejected():
    item = proposal(estimated_loss=10_001)
    with pytest.raises(PaperExecutionError, match="risk budget"):
        PaperExecutionEngine().submit(item, approval_for(item), NOW, RiskBudget(2_000_000))


def test_sqlite_ledger_persists_fills_and_blocks_duplicates_after_restart(tmp_path):
    database = tmp_path / "paper-ledger.sqlite3"
    item = proposal()
    PaperExecutionEngine(ledger=SQLitePaperLedger(database)).submit(
        item, approval_for(item), NOW + timedelta(seconds=1), RiskBudget(2_000_000)
    )
    restarted = PaperExecutionEngine(ledger=SQLitePaperLedger(database))
    assert len(restarted.ledger.list_fills()) == 1
    with pytest.raises(PaperExecutionError, match="already been consumed"):
        restarted.submit(
            item, approval_for(item), NOW + timedelta(seconds=2), RiskBudget(2_000_000)
        )


def test_sqlite_ledger_persists_kill_switch_after_restart(tmp_path):
    database = tmp_path / "paper-ledger.sqlite3"
    PaperExecutionEngine(ledger=SQLitePaperLedger(database)).trip_kill_switch()
    restarted = PaperExecutionEngine(ledger=SQLitePaperLedger(database))
    assert restarted.ledger.kill_switch is KillSwitchState.TRIPPED
    item = proposal()
    with pytest.raises(PaperExecutionError, match="kill switch"):
        restarted.submit(item, approval_for(item), NOW, RiskBudget(2_000_000))


def test_sqlite_ledger_atomic_unique_proposal_id(tmp_path):
    ledger, item = SQLitePaperLedger(tmp_path / "paper-ledger.sqlite3"), proposal()
    fill = PaperExecutionEngine().submit(
        item, approval_for(item), NOW + timedelta(seconds=1), RiskBudget(2_000_000)
    )
    ledger.record_fill(fill)
    with pytest.raises(PaperExecutionError, match="already been consumed"):
        ledger.record_fill(fill)
