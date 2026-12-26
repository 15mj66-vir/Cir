from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_attribution import build_paper_attribution
from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_performance import EquityObservation, calculate_paper_performance
from akhand_arth.paper_risk_dashboard import build_paper_portfolio_risk_dashboard
from akhand_arth.portfolio_risk import (
    PortfolioPosition,
    PortfolioRiskLimits,
    evaluate_portfolio_risk,
)


def fill():
    return SimpleNamespace(
        fill_id="fill-1",
        approval_request_id="approval-1",
        asset="NIFTY",
        quantity=10,
        fill_price=100.0,
        notional=1_000.0,
        total_costs=10.0,
        slippage_cost=2.0,
        brokerage=5.0,
        other_costs=3.0,
        filled_at_utc="2026-12-26T10:00:00+00:00",
        execution_mode="paper_only",
        live_order_submitted=False,
    )


def test_dashboard_combines_reconciled_cash_risk_attribution_and_performance(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    ledger.record_buy(fill())
    snapshot = ledger.snapshot(marks={"NIFTY": 110})
    reconciliation = ledger.reconcile()
    risk = evaluate_portfolio_risk(
        (PortfolioPosition("NIFTY", 1_100, 5),),
        PortfolioRiskLimits(capital=10_000),
        current_equity=snapshot.total_equity,
        peak_equity=snapshot.total_equity,
    )
    attribution = build_paper_attribution(
        snapshot, asset_to_sector={"NIFTY": "Index"}
    )
    guardian = SimpleNamespace(
        allowed=True, adjusted_allocations={"NIFTY": 1_000},
        vetoes=(), warnings=("Correlation watch",),
    )
    start = datetime(2026, 12, 25, tzinfo=UTC)
    performance = calculate_paper_performance(
        initial_equity=10_000,
        equity_curve=(
            EquityObservation(start, 10_000),
            EquityObservation(start.replace(day=26), 10_090),
        ),
        closed_trade_pnls=(50, -10),
    )

    dashboard = build_paper_portfolio_risk_dashboard(
        snapshot, reconciliation, risk, guardian, attribution,
        performance=performance,
    )
    assert dashboard.total_equity == pytest.approx(10_090)
    assert dashboard.cash_fraction == pytest.approx(8_990 / 10_090)
    assert dashboard.capital_utilization_fraction == pytest.approx(1_100 / 10_090)
    assert dashboard.asset_weights == {"NIFTY": pytest.approx(0.11)}
    assert dashboard.sector_weights == {"Index": pytest.approx(1_100 / 10_090)}
    assert dashboard.performance_total_return == pytest.approx(0.009)
    assert dashboard.accounting_reconciled
    assert dashboard.risk_allowed and dashboard.guardian_allowed
    assert "Risk Guardian warning: Correlation watch" in dashboard.alerts
    assert dashboard.execution_mode == "paper_only"
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    audit.record_risk_dashboard(dashboard_id="dashboard-1", dashboard=dashboard)
    assert audit.verify().valid
    assert audit.verify().event_count == 1


def test_dashboard_fails_closed_when_accounting_is_not_reconciled(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    snapshot = ledger.snapshot()
    reconciliation = SimpleNamespace(reconciled=False)
    risk = evaluate_portfolio_risk(
        (), PortfolioRiskLimits(capital=10_000),
        current_equity=10_000, peak_equity=10_000,
    )
    attribution = build_paper_attribution(snapshot, asset_to_sector={})
    guardian = SimpleNamespace(
        allowed=True, adjusted_allocations={}, vetoes=(), warnings=()
    )
    with pytest.raises(ValueError, match="accounting is not reconciled"):
        build_paper_portfolio_risk_dashboard(
            snapshot, reconciliation, risk, guardian, attribution
        )


def test_dashboard_surfaces_risk_vetoes_and_guardian_alerts(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    ledger.record_buy(fill())
    snapshot = ledger.snapshot(marks={"NIFTY": 110})
    risk = evaluate_portfolio_risk(
        (PortfolioPosition("NIFTY", 4_000, 200),),
        PortfolioRiskLimits(capital=10_000),
        current_equity=snapshot.total_equity,
        peak_equity=snapshot.total_equity,
    )
    attribution = build_paper_attribution(
        snapshot, asset_to_sector={"NIFTY": "Index"}
    )
    guardian = SimpleNamespace(
        allowed=False, adjusted_allocations={}, vetoes=("VaR limit exceeded",),
        warnings=(),
    )
    dashboard = build_paper_portfolio_risk_dashboard(
        snapshot, ledger.reconcile(), risk, guardian, attribution
    )
    assert not dashboard.risk_allowed
    assert not dashboard.guardian_allowed
    assert any("Risk: NIFTY: asset concentration" in alert for alert in dashboard.alerts)
    assert "Risk Guardian: VaR limit exceeded" in dashboard.alerts
