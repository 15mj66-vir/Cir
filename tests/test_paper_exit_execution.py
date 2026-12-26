from datetime import UTC, datetime

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_exit_execution import (
    PaperExitApproval,
    simulate_approved_paper_exit,
)
from akhand_arth.paper_kill_switch import PaperExitProposal


def proposal():
    return PaperExitProposal(
        position_id="position-1",
        asset="NIFTY",
        quantity=10,
        mark_price=98.0,
        stop_price=99.0,
        trigger="CALLER_MARK_AT_OR_BELOW_STOP",
        proposed_reference_price=99.0,
    )


def make_account(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    # Seed a legitimate open paper position through the accounting API.
    from types import SimpleNamespace

    fill = SimpleNamespace(
        execution_mode="paper_only",
        live_order_submitted=False,
        fill_id="buy-1",
        approval_request_id="approval-1",
        asset="NIFTY",
        quantity=10,
        fill_price=90.0,
        notional=900.0,
        total_costs=0.0,
        slippage_cost=0.0,
        brokerage=0.0,
        other_costs=0.0,
        filled_at_utc="2026-12-26T09:00:00+00:00",
    )
    ledger.record_buy(fill)
    return ledger


def test_yes_approval_posts_simulated_exit_and_reconciles(tmp_path):
    ledger = make_account(tmp_path)
    result = simulate_approved_paper_exit(
        proposal(),
        PaperExitApproval("position-1", "YES", True, approval_id="exit-approval-1"),
        exit_price=98.5,
        brokerage=2.0,
        other_costs=1.0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        accounting=ledger,
    )
    assert result.approved
    assert result.posted_to_accounting
    assert result.simulated_price == 98.5
    assert result.realized_pnl == pytest.approx(82.0)
    assert ledger.snapshot().positions == {}
    assert ledger.reconcile().reconciled


def test_no_or_stale_approval_does_not_post_exit(tmp_path):
    ledger = make_account(tmp_path)
    with pytest.raises(ValueError, match="authorized YES"):
        simulate_approved_paper_exit(
            proposal(),
            PaperExitApproval("position-1", "NO", False, approval_id="exit-approval-no"),
            exit_price=98.5,
            brokerage=0,
            other_costs=0,
            occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
            accounting=ledger,
        )
    assert ledger.snapshot().positions == {"NIFTY": 10}


def test_exit_cannot_exceed_position_or_use_mismatched_approval(tmp_path):
    ledger = make_account(tmp_path)
    with pytest.raises(ValueError, match="does not match"):
        simulate_approved_paper_exit(
            proposal(),
            PaperExitApproval("another-position", "YES", True, approval_id="exit-approval-other"),
            exit_price=98.5,
            brokerage=0,
            other_costs=0,
            occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
            accounting=ledger,
        )
    too_large = PaperExitProposal(
        "position-1", "NIFTY", 11, 98, 99, "CALLER_MARK_AT_OR_BELOW_STOP", 99
    )
    with pytest.raises(ValueError, match="exceeds"):
        simulate_approved_paper_exit(
            too_large,
            PaperExitApproval("position-1", "YES", True, approval_id="exit-approval-1"),
            exit_price=98.5,
            brokerage=0,
            other_costs=0,
            occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
            accounting=ledger,
        )


def test_audit_trail_records_simulated_exit(tmp_path):
    from akhand_arth.paper_audit import PaperAuditTrail

    ledger = make_account(tmp_path)
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    simulate_approved_paper_exit(
        proposal(),
        PaperExitApproval("position-1", "YES", True, approval_id="exit-approval-1"),
        exit_price=98.5,
        brokerage=2.0,
        other_costs=1.0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        accounting=ledger,
        audit_trail=audit,
    )
    assert audit.verify().valid
    assert audit.verify().event_count == 2


def test_exit_approval_is_single_use_even_if_exit_inputs_change_after_restart(tmp_path):
    ledger = make_account(tmp_path)
    approval = PaperExitApproval(
        "position-1", "YES", True, approval_id="one-time-exit-yes-001"
    )
    kwargs = {
        "exit_price": 98.5,
        "brokerage": 2.0,
        "other_costs": 1.0,
        "occurred_at": datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    }
    partial_proposal = PaperExitProposal(
        "position-1", "NIFTY", 5, 98, 99, "CALLER_MARK_AT_OR_BELOW_STOP", 99
    )
    simulate_approved_paper_exit(
        partial_proposal, approval, accounting=ledger, **kwargs
    )
    reopened = PaperAccountingLedger(
        tmp_path / "account.sqlite", initial_cash=10_000
    )
    with pytest.raises(ValueError, match="exit approval has already been consumed"):
        simulate_approved_paper_exit(
            partial_proposal,
            approval,
            exit_price=97.0,
            brokerage=0.0,
            other_costs=0.0,
            occurred_at=datetime(2026, 12, 26, 10, 1, tzinfo=UTC),
            accounting=reopened,
        )
    assert reopened.snapshot().positions == {"NIFTY": 5}
    assert reopened.reconcile().reconciled


def test_exit_approval_claim_rolls_back_when_sell_is_rejected(tmp_path):
    ledger = make_account(tmp_path)
    approval = PaperExitApproval(
        "position-1", "YES", True, approval_id="retry-after-invalid-quantity"
    )
    too_large = PaperExitProposal(
        "position-1", "NIFTY", 11, 98, 99, "CALLER_MARK_AT_OR_BELOW_STOP", 99
    )
    with pytest.raises(ValueError, match="exceeds"):
        simulate_approved_paper_exit(
            too_large,
            approval,
            exit_price=98.5,
            brokerage=0,
            other_costs=0,
            occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
            accounting=ledger,
        )
    # Validation failed before the transaction: the same approval remains usable
    # for the corrected proposal.
    result = simulate_approved_paper_exit(
        proposal(),
        approval,
        exit_price=98.5,
        brokerage=0,
        other_costs=0,
        occurred_at=datetime(2026, 12, 26, 10, 1, tzinfo=UTC),
        accounting=ledger,
    )
    assert result.posted_to_accounting
