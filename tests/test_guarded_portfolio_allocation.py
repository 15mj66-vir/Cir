from dataclasses import replace
from types import SimpleNamespace

import pytest

from akhand_arth.capital_allocation import CapitalAllocationConstraints
from akhand_arth.portfolio_allocation_gate import (
    build_guarded_reconciled_capital_allocation,
    build_reconciled_capital_allocation,
)
from akhand_arth.portfolio_stress import build_covariance_stress_report


def inputs(*, stress_var=5_000):
    reports = {
        asset: SimpleNamespace(
            instrument_id=f"{asset}-ID",
            interval_seconds=60,
            eligible_for_signal=True,
            reasons=(),
            discrepancies=(),
            report_id=f"report-{asset}",
        )
        for asset in ("A", "B")
    }
    readiness = SimpleNamespace(
        ready=True,
        interval_seconds=60,
        assets=tuple(
            SimpleNamespace(
                asset=asset,
                instrument_id=f"{asset}-ID",
                ready=True,
                signal_eligible=True,
            )
            for asset in ("A", "B")
        ),
    )
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        reconciliation_lineage={
            asset: {
                "report_id": f"report-{asset}",
                "instrument_id": f"{asset}-ID",
                "interval_seconds": 60,
                "matched_timestamps_sha256": f"hash-{asset}",
            }
            for asset in ("A", "B")
        },
        dataset_lineage={"A": ("batch-A",), "B": ("batch-B",)},
        minimum_variance_weights={"A": 0.6, "B": 0.4},
        correlation={"A": {"A": 1.0, "B": 0.9}, "B": {"A": 0.9, "B": 1.0}},
        covariance={"A": {"A": 0.0004, "B": 0.0001}, "B": {"A": 0.0001, "B": 0.0009}},
        returns={
            "A": tuple((index - 10) / 100_000 for index in range(100)),
            "B": tuple((index - 20) / 100_000 for index in range(100)),
        },
    )
    initial = build_reconciled_capital_allocation(
        readiness,
        analytics,
        reports,
        CapitalAllocationConstraints(capital=2_000_000),
        planned_risk_fractions={"A": 0.001, "B": 0.001},
        liquidity_capacities={"A": 1_000_000, "B": 1_000_000},
        current_equity=2_000_000,
        peak_equity=2_000_000,
    )
    stress = build_covariance_stress_report(
        analytics,
        weights={
            asset: item.allocation_amount / 2_000_000
            for asset, item in initial.allocation.allocations.items()
        },
        capital=2_000_000,
        simulation_count=2_000,
        seed=17,
    )
    stress = replace(
        stress,
        parametric_var=stress_var,
        parametric_expected_shortfall=stress_var * 1.2,
        monte_carlo_var=stress_var,
        monte_carlo_expected_shortfall=stress_var * 1.2,
    )
    return readiness, analytics, reports, stress


def build(data):
    readiness, analytics, reports, stress = data
    return build_guarded_reconciled_capital_allocation(
        readiness,
        analytics,
        reports,
        CapitalAllocationConstraints(capital=2_000_000),
        planned_risk_fractions={"A": 0.001, "B": 0.001},
        liquidity_capacities={"A": 1_000_000, "B": 1_000_000},
        stress=stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        current_equity=2_000_000,
        peak_equity=2_000_000,
    )


def test_guardian_is_integrated_and_adjusted_allocation_revalidated():
    result = build(inputs())
    assert result.risk_guardian_passed
    assert result.risk_guardian_report is not None
    assert result.allocation.allowed
    assert result.approval_required
    assert result.execution_mode == "paper_only"
    assert sum(
        item.allocation_amount for item in result.allocation.allocations.values()
    ) == pytest.approx(1_000_000)
    assert result.allocation.total_planned_risk == pytest.approx(1_000)
    assert result.covariance_stress_report is not None
    expected_weights = {
        asset: item.allocation_amount / result.allocation.capital
        for asset, item in result.allocation.allocations.items()
    }
    assert result.covariance_stress_report.portfolio_weights == pytest.approx(
        expected_weights
    )
    assert result.covariance_stress_report.capital == result.allocation.capital
    assert result.risk_attribution is not None
    assert sum(result.risk_attribution.var_contribution.values()) == pytest.approx(
        result.risk_attribution.total_var
    )
    assert sum(
        result.risk_attribution.expected_shortfall_contribution.values()
    ) == pytest.approx(result.risk_attribution.total_expected_shortfall)
    assert len(result.historical_stress_results) == 2
    assert {
        item.scenario for item in result.historical_stress_results
    } == {
        "historical_95pct_marginal_tail",
        "historical_99pct_marginal_tail",
    }


def test_guardian_veto_blocks_final_allocation():
    result = build(inputs(stress_var=40_000))
    assert not result.risk_guardian_passed
    assert not result.allocation.allowed
    assert not result.allocation.allocations
    assert "VaR exceeds Risk Guardian limit" in result.allocation.violations


def test_guardian_rejects_missing_sector_classification():
    readiness, analytics, reports, stress = inputs()
    with pytest.raises(ValueError, match="sector mapping"):
        build_guarded_reconciled_capital_allocation(
            readiness,
            analytics,
            reports,
            CapitalAllocationConstraints(capital=2_000_000),
            planned_risk_fractions={"A": 0.001, "B": 0.001},
            liquidity_capacities={"A": 1_000_000, "B": 1_000_000},
            stress=stress,
            asset_to_sector={"A": "Index"},
            current_equity=2_000_000,
            peak_equity=2_000_000,
        )

def test_final_gate_aggregates_split_existing_positions_by_asset():
    from akhand_arth.portfolio_risk import PortfolioPosition

    readiness, analytics, reports, stress = inputs()
    result = build_guarded_reconciled_capital_allocation(
        readiness,
        analytics,
        reports,
        CapitalAllocationConstraints(capital=2_000_000),
        planned_risk_fractions={"A": 0.001, "B": 0.001},
        liquidity_capacities={"A": 1_000_000, "B": 1_000_000},
        stress=stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        existing_positions=(
            PortfolioPosition("A", 100_000, 6_000),
            PortfolioPosition("A", 100_000, 6_000),
        ),
        current_equity=2_000_000,
        peak_equity=2_000_000,
    )
    assert not result.allocation.allowed
    assert not result.allocation.allocations
    assert any(
        "single-position planned risk limit exceeded" in item
        for item in result.allocation.violations
    )

