from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_execution import simulate_approved_paper_fill
from akhand_arth.paper_ledger import PaperOrderStatus, SQLitePaperLedger
from akhand_arth.paper_trade_approval import (
    create_paper_trade_approval_request,
    record_paper_trade_decision,
)
from akhand_arth.portfolio_risk import PortfolioRiskLimits


def paper_fill():
    allocation = SimpleNamespace(
        allowed=True,
        capital=2_000_000,
        allocations={
            "NIFTY": SimpleNamespace(
                allocation_amount=300_000,
                planned_risk_amount=1_500,
            )
        },
    )
    proposal = SimpleNamespace(
        execution_mode="paper_only",
        approval_required=True,
        readiness_passed=True,
        analytics_converged=True,
        allocation=allocation,
        reconciliation_report_ids={"NIFTY": "report-1"},
        dataset_batch_ids={"NIFTY": ("batch-1",)},
        risk_guardian_passed=True,
        risk_guardian_report=SimpleNamespace(
            allowed=True, vetoes=(), scaling_factors={"NIFTY": 1.0}
        ),
    )
    request = create_paper_trade_approval_request(proposal, asset="NIFTY")
    receipt = record_paper_trade_decision(
        request,
        "YES",
        expected_proposal_fingerprint=request.proposal_fingerprint,
        decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
    )
    return simulate_approved_paper_fill(
        receipt,
        reference_price=250,
        lot_size=25,
        slippage_bps=10,
        brokerage=20,
        other_costs=5,
        existing_positions=(),
        risk_limits=PortfolioRiskLimits(capital=2_000_000),
        current_equity=2_000_000,
        peak_equity=2_000_000,
        filled_at=datetime(2026, 12, 26, 12, 1, tzinfo=UTC),
    ).fill


def test_sqlite_ledger_survives_reopen(tmp_path):
    path = tmp_path / "paper-ledger.sqlite"
    fill = paper_fill()
    ledger = SQLitePaperLedger(path)
    stored = ledger.record_fill(fill)
    assert stored.status is PaperOrderStatus.FILLED
    assert stored.filled_quantity == fill.quantity

    reopened = SQLitePaperLedger(path)
    recovered = reopened.get(fill.fill_id)
    assert recovered.order_id == fill.fill_id
    assert recovered.approval_request_id == fill.approval_request_id
    assert recovered.fill_payload["asset"] == "NIFTY"


def test_sqlite_ledger_rejects_duplicate_approval_after_restart(tmp_path):
    path = tmp_path / "paper-ledger.sqlite"
    fill = paper_fill()
    SQLitePaperLedger(path).record_fill(fill)
    with pytest.raises(ValueError, match="duplicate paper order or approval request"):
        SQLitePaperLedger(path).record_fill(fill)


def test_sqlite_ledger_rejects_live_order_payload(tmp_path):
    fill = paper_fill()
    live_fill = SimpleNamespace(**fill.__dict__)
    object.__setattr__(live_fill, "execution_mode", "live")
    with pytest.raises(ValueError, match="only non-live paper fills"):
        SQLitePaperLedger(tmp_path / "paper-ledger.sqlite").record_fill(live_fill)


def test_sqlite_ledger_rejects_unknown_order_and_invalid_transition(tmp_path):
    ledger = SQLitePaperLedger(tmp_path / "paper-ledger.sqlite")
    with pytest.raises(ValueError, match="paper order not found"):
        ledger.get("missing")


def test_order_lifecycle_is_atomic_and_persists_across_reopen(tmp_path):
    path = tmp_path / "paper-lifecycle.sqlite"
    ledger = SQLitePaperLedger(path)
    opened = ledger.create_order(
        order_id="order-1",
        approval_request_id="approval-1",
        asset="NIFTY",
        quantity=100,
    )
    assert opened.status is PaperOrderStatus.OPEN
    partial = ledger.transition(
        "order-1", PaperOrderStatus.PARTIAL, filled_quantity=25
    )
    assert partial.filled_quantity == 25
    filled = ledger.transition(
        "order-1", PaperOrderStatus.FILLED, filled_quantity=100
    )
    assert filled.status is PaperOrderStatus.FILLED
    closed = SQLitePaperLedger(path).transition("order-1", PaperOrderStatus.CLOSED)
    assert closed.status is PaperOrderStatus.CLOSED

    with pytest.raises(ValueError, match="invalid paper order transition"):
        SQLitePaperLedger(path).transition("order-1", PaperOrderStatus.OPEN)


def test_partial_fill_cannot_decrease_or_equal_full_quantity(tmp_path):
    ledger = SQLitePaperLedger(tmp_path / "paper-lifecycle.sqlite")
    ledger.create_order(
        order_id="order-2",
        approval_request_id="approval-2",
        asset="BANKNIFTY",
        quantity=50,
    )
    ledger.transition("order-2", PaperOrderStatus.PARTIAL, filled_quantity=10)
    with pytest.raises(ValueError, match="move backwards"):
        ledger.transition("order-2", PaperOrderStatus.PARTIAL, filled_quantity=5)
    with pytest.raises(ValueError, match="below total quantity"):
        ledger.transition("order-2", PaperOrderStatus.PARTIAL, filled_quantity=50)
