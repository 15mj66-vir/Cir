from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_execution import (
    PaperPositionLedger,
    simulate_approved_paper_fill,
)
from akhand_arth.paper_trade_approval import (
    create_paper_trade_approval_request,
    record_paper_trade_decision,
)
from akhand_arth.portfolio_risk import PortfolioPosition, PortfolioRiskLimits


def approved_receipt():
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
    return record_paper_trade_decision(
        request,
        "YES",
        expected_proposal_fingerprint=request.proposal_fingerprint,
        decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
    )


def simulate(receipt=None, **overrides):
    args = {
        "reference_price": 250.0,
        "lot_size": 25,
        "slippage_bps": 10.0,
        "brokerage": 20.0,
        "other_costs": 5.0,
        "existing_positions": (),
        "risk_limits": PortfolioRiskLimits(capital=2_000_000),
        "current_equity": 2_000_000,
        "peak_equity": 2_000_000,
        "filled_at": datetime(2026, 12, 26, 12, 1, tzinfo=UTC),
    }
    args.update(overrides)
    return simulate_approved_paper_fill(
        approved_receipt() if receipt is None else receipt, **args
    )


def test_approved_paper_fill_models_lots_slippage_and_costs():
    result = simulate()
    fill = result.fill
    assert fill.quantity % 25 == 0
    assert fill.fill_price == pytest.approx(250.25)
    assert fill.notional == pytest.approx(fill.quantity * 250.25)
    assert fill.slippage_cost == pytest.approx(fill.quantity * 0.25)
    assert fill.total_costs == pytest.approx(fill.slippage_cost + 25)
    assert fill.planned_risk_including_costs == pytest.approx(1500 + fill.total_costs)
    assert fill.execution_mode == "paper_only"
    assert not fill.live_order_submitted
    assert result.risk_report.allowed


def test_declined_receipt_cannot_simulate_fill():
    receipt = approved_receipt()
    declined = SimpleNamespace(**receipt.__dict__)
    object.__setattr__(declined, "authorized", False)
    object.__setattr__(declined, "decision", "NO")
    with pytest.raises((ValueError, TypeError)):
        simulate(declined)


def test_pre_fill_risk_recheck_blocks_concentration_breach():
    with pytest.raises(ValueError, match="pre-fill portfolio risk recheck"):
        simulate(
            existing_positions=(PortfolioPosition("NIFTY", 500_000, 1_000),)
        )


def test_invalid_lot_and_naive_fill_time_are_rejected():
    with pytest.raises(ValueError, match="lot size"):
        simulate(lot_size=0)
    with pytest.raises(ValueError, match="timezone-aware"):
        simulate(filled_at=datetime(2026, 12, 26, 12, 1))


def test_ledger_is_immutable_and_rejects_duplicate_approval():
    result = simulate()
    ledger = PaperPositionLedger()
    updated = ledger.append(result.fill)
    assert ledger.fills == ()
    assert len(updated.fills) == 1
    with pytest.raises(ValueError, match="duplicate paper fill ID"):
        updated.append(result.fill)
