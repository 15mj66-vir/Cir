from dataclasses import replace
from types import SimpleNamespace

import pytest

from akhand_arth.capital_allocation import (
    AssetAllocation,
    CapitalAllocationReport,
)
from akhand_arth.portfolio_risk import PortfolioPosition
from akhand_arth.portfolio_stress import build_covariance_stress_report
from akhand_arth.portfolio_risk_guardian import (
    RiskGuardianLimits,
    evaluate_risk_guardian,
)


def fixtures(*, var=10_000, es=12_000, correlation=0.9):
    allocation = CapitalAllocationReport(
        allowed=True,
        capital=1_000_000,
        reserved_cash=100_000,
        existing_exposure=0,
        proposed_exposure=600_000,
        remaining_cash=400_000,
        total_planned_risk=3_000,
        allocations={
            "A": AssetAllocation("A", 0.3, 300_000, 1_500, 500_000),
            "B": AssetAllocation("B", 0.3, 300_000, 1_500, 500_000),
        },
        violations=(),
    )
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        correlation={
            "A": {"A": 1.0, "B": correlation},
            "B": {"A": correlation, "B": 1.0},
        },
        covariance={
            "A": {"A": 0.000004, "B": 0.000001},
            "B": {"A": 0.000001, "B": 0.000009},
        },
    )
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.3, "B": 0.3},
        capital=1_000_000,
        simulation_count=2_000,
        seed=11,
    )
    stress = replace(
        stress,
        parametric_var=var,
        parametric_expected_shortfall=es,
        monte_carlo_var=var,
        monte_carlo_expected_shortfall=es,
    )
    return allocation, analytics, stress


def test_guardian_scales_high_correlation_cluster():
    allocation, analytics, stress = fixtures()
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
    )
    assert report.allowed
    assert report.correlated_clusters == (("A", "B"),)
    assert sum(report.adjusted_allocations.values()) == pytest.approx(500_000)
    assert report.scaling_factors["A"] == pytest.approx(5 / 6)
    assert report.warnings


def test_guardian_vetoes_excessive_parametric_tail_risk():
    allocation, analytics, stress = fixtures(var=20_000, es=30_000)
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
    )
    assert not report.allowed
    assert not report.adjusted_allocations
    assert "VaR exceeds Risk Guardian limit" in report.vetoes
    assert "expected shortfall exceeds Risk Guardian limit" in report.vetoes


def test_guardian_scales_sector_concentration():
    allocation, analytics, stress = fixtures(correlation=0.2)
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        limits=RiskGuardianLimits(max_sector_weight=0.5),
    )
    assert report.allowed
    assert sum(report.adjusted_allocations.values()) == pytest.approx(500_000)
    assert report.scaling_factors["A"] == pytest.approx(5 / 6)


def test_guardian_requires_complete_sector_map_and_converged_analytics():
    allocation, analytics, stress = fixtures()
    with pytest.raises(ValueError, match="sector mapping"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index"},
        )
    analytics.converged = False
    with pytest.raises(ValueError, match="converged analytics"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index", "B": "Index"},
        )


def test_guardian_fails_closed_if_primary_allocation_is_blocked():
    allocation, analytics, stress = fixtures()
    blocked = CapitalAllocationReport(
        False, 1_000_000, 100_000, 0, 0, 1_000_000, 0, {}, ("risk breach",)
    )
    report = evaluate_risk_guardian(
        blocked,
        analytics,
        stress,
        asset_to_sector={},
    )
    assert not report.allowed
    assert report.vetoes == ("primary allocation gate is blocked",)


def test_guardian_vetoes_explicit_scenario_loss():
    allocation, analytics, stress = fixtures()
    scenario = SimpleNamespace(loss_fraction_of_capital=0.02)
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        scenario_results=(scenario,),
    )
    assert not report.allowed
    assert "explicit stress scenario exceeds Risk Guardian loss limit" in report.vetoes

def test_guardian_rejects_non_finite_stress_evidence():
    allocation, analytics, stress = fixtures()
    stress = replace(stress, parametric_var=float("nan"))
    with pytest.raises(ValueError, match="parametric_var must be finite"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index", "B": "Index"},
        )


def test_guardian_rejects_asymmetric_or_invalid_correlation_matrix():
    allocation, analytics, stress = fixtures()
    analytics.correlation["B"]["A"] = 0.2
    with pytest.raises(ValueError, match="symmetric and bounded"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index", "B": "Index"},
        )


def test_guardian_rejects_invalid_scenario_loss_fraction():
    allocation, analytics, stress = fixtures()
    scenario = SimpleNamespace(loss_fraction_of_capital=float("inf"))
    with pytest.raises(ValueError, match="scenario loss fractions"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index", "B": "Index"},
            scenario_results=(scenario,),
        )




def test_guardian_includes_existing_positions_in_sector_and_cluster_caps():
    allocation, analytics, stress = fixtures()
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        existing_positions=(PortfolioPosition("A", 100_000, 500),),
    )
    assert report.allowed
    assert report.sector_weights["Index"] == pytest.approx(0.5)
    assert sum(report.adjusted_allocations.values()) == pytest.approx(400_000)
    assert report.adjusted_allocations["A"] == pytest.approx(200_000)
    assert report.adjusted_allocations["B"] == pytest.approx(200_000)
    assert report.scaling_factors["A"] == pytest.approx(2 / 3)
    assert report.scaling_factors["B"] == pytest.approx(2 / 3)


def test_guardian_vetoes_existing_exposure_already_over_sector_limit():
    allocation, analytics, stress = fixtures()
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        existing_positions=(PortfolioPosition("A", 600_000, 500),),
    )
    assert not report.allowed
    assert not report.adjusted_allocations
    assert any("existing sector exposure exceeds" in item for item in report.vetoes)



def test_guardian_includes_existing_positions_in_correlated_cluster_cap():
    allocation, analytics, stress = fixtures()
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Other"},
        existing_positions=(PortfolioPosition("A", 100_000, 500),),
    )
    assert report.allowed
    assert report.correlated_clusters == (("A", "B"),)
    assert sum(report.adjusted_allocations.values()) == pytest.approx(400_000)
    assert report.adjusted_allocations["A"] == pytest.approx(200_000)
    assert report.adjusted_allocations["B"] == pytest.approx(200_000)


def test_guardian_vetoes_existing_correlated_cluster_above_limit():
    allocation, analytics, stress = fixtures()
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Other"},
        existing_positions=(
            PortfolioPosition("A", 300_000, 500),
            PortfolioPosition("B", 300_000, 500),
        ),
    )
    assert not report.allowed
    assert not report.adjusted_allocations
    assert any("existing high-correlation cluster" in item for item in report.vetoes)



def test_guardian_vetoes_monte_carlo_var_even_when_parametric_var_passes():
    allocation, analytics, stress = fixtures(var=10_000, es=12_000)
    stress = replace(stress, monte_carlo_var=20_000, monte_carlo_expected_shortfall=22_000)
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
    )
    assert not report.allowed
    assert "VaR exceeds Risk Guardian limit" in report.vetoes
    assert "expected shortfall exceeds Risk Guardian limit" in report.vetoes


def test_guardian_vetoes_monte_carlo_expected_shortfall_breach():
    allocation, analytics, stress = fixtures(var=10_000, es=12_000)
    stress = replace(stress, monte_carlo_expected_shortfall=20_000)
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
    )
    assert not report.allowed
    assert "expected shortfall exceeds Risk Guardian limit" in report.vetoes


def test_guardian_rejects_covariance_stress_from_different_portfolio_weights():
    allocation, analytics, _ = fixtures()
    analytics.covariance = {
        "A": {"A": 0.000004, "B": 0.000001},
        "B": {"A": 0.000001, "B": 0.000009},
    }
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.2, "B": 0.4},
        capital=1_000_000,
        simulation_count=1_000,
        seed=5,
    )
    with pytest.raises(ValueError, match="weights do not match held and proposed portfolio"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            stress,
            asset_to_sector={"A": "Index", "B": "Index"},
        )


def test_guardian_accepts_covariance_stress_for_exact_proposed_portfolio():
    allocation, analytics, _ = fixtures()
    analytics.covariance = {
        "A": {"A": 0.000004, "B": 0.000001},
        "B": {"A": 0.000001, "B": 0.000009},
    }
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.3, "B": 0.3},
        capital=1_000_000,
        simulation_count=1_000,
        seed=5,
    )
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
    )
    assert report.allowed


def test_guardian_validates_covariance_stress_including_existing_positions():
    allocation, analytics, _ = fixtures()
    analytics.covariance = {
        "A": {"A": 0.000004, "B": 0.000001},
        "B": {"A": 0.000001, "B": 0.000009},
    }
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.4, "B": 0.3},
        capital=1_000_000,
        simulation_count=1_000,
        seed=6,
    )
    report = evaluate_risk_guardian(
        allocation,
        analytics,
        stress,
        asset_to_sector={"A": "Index", "B": "Index"},
        existing_positions=(PortfolioPosition("A", 100_000, 500),),
    )
    assert report.allowed



def test_guardian_rejects_untyped_covariance_stress_evidence():
    allocation, analytics, stress = fixtures()
    untyped = SimpleNamespace(
        parametric_var=stress.parametric_var,
        parametric_expected_shortfall=stress.parametric_expected_shortfall,
        monte_carlo_var=stress.monte_carlo_var,
        monte_carlo_expected_shortfall=stress.monte_carlo_expected_shortfall,
        simulation_count=stress.simulation_count,
        confidence=stress.confidence,
    )
    with pytest.raises(ValueError, match="typed covariance stress report"):
        evaluate_risk_guardian(
            allocation,
            analytics,
            untyped,
            asset_to_sector={"A": "Index", "B": "Index"},
        )
