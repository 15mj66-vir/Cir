from types import SimpleNamespace

import pytest

from akhand_arth.portfolio_stress import (
    StressScenario,
    build_historical_stress_scenarios,
    build_covariance_stress_report,
    build_portfolio_risk_attribution,
    evaluate_stress_scenarios,
)


def test_stress_applies_explicit_shocks_to_signed_exposure():
    results = evaluate_stress_scenarios(
        {"NIFTY": 500_000, "BANK": -200_000},
        (StressScenario("selloff", {"NIFTY": -0.05, "BANK": -0.03}),),
        capital=2_000_000,
    )
    result = results[0]
    assert result.asset_pnl["NIFTY"] == pytest.approx(-25_000)
    assert result.asset_pnl["BANK"] == pytest.approx(6_000)
    assert result.pnl == pytest.approx(-19_000)
    assert result.loss_fraction_of_capital == pytest.approx(0.0095)
    assert not result.emergency_threshold_breached


def test_stress_flags_emergency_threshold_breach():
    results = evaluate_stress_scenarios(
        {"A": 500_000},
        (StressScenario("gap_down", {"A": -0.10}),),
        capital=2_000_000,
    )
    assert results[0].emergency_threshold_breached


def test_stress_requires_exact_asset_coverage_without_filling():
    with pytest.raises(ValueError, match="exactly all held assets"):
        evaluate_stress_scenarios(
            {"A": 100_000, "B": 200_000},
            (StressScenario("incomplete", {"A": -0.1}),),
            capital=1_000_000,
        )


def test_stress_rejects_invalid_inputs_and_duplicate_names():
    with pytest.raises(ValueError, match="below -100%"):
        evaluate_stress_scenarios(
            {"A": 100_000},
            (StressScenario("invalid", {"A": -1.1}),),
            capital=1_000_000,
        )
    with pytest.raises(ValueError, match="unique"):
        evaluate_stress_scenarios(
            {"A": 100_000},
            (
                StressScenario("same", {"A": 0.01}),
                StressScenario("same", {"A": -0.01}),
            ),
            capital=1_000_000,
        )


def test_stress_rejects_empty_positions_and_non_positive_capital():
    with pytest.raises(ValueError, match="at least one position"):
        evaluate_stress_scenarios({}, (), capital=1_000_000)
    with pytest.raises(ValueError, match="capital must be finite and positive"):
        evaluate_stress_scenarios(
            {"A": 100_000}, (), capital=0
        )


def test_covariance_stress_reports_contributions_and_repeatable_monte_carlo():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    kwargs = {
        "weights": {"A": 0.6, "B": 0.4},
        "capital": 2_000_000,
        "confidence": 0.95,
        "simulation_count": 2_000,
        "seed": 42,
    }
    first = build_covariance_stress_report(analytics, **kwargs)
    second = build_covariance_stress_report(analytics, **kwargs)
    assert sum(first.variance_contribution.values()) == pytest.approx(
        0.6**2 * 0.0004 + 2 * 0.6 * 0.4 * 0.0001 + 0.4**2 * 0.0009
    )
    assert sum(first.volatility_contribution.values()) == pytest.approx(
        (sum(first.variance_contribution.values())) ** 0.5
    )
    assert first.parametric_var > 0
    assert first.parametric_expected_shortfall > first.parametric_var
    assert first.monte_carlo_var == second.monte_carlo_var
    assert first.monte_carlo_expected_shortfall == second.monte_carlo_expected_shortfall


def test_covariance_stress_rejects_invalid_weights_or_unconverged_analytics():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=False,
        covariance={"A": {"A": 0.1, "B": 0.0}, "B": {"A": 0.0, "B": 0.1}},
    )
    with pytest.raises(ValueError, match="converged multi-asset"):
        build_covariance_stress_report(
            analytics,
            weights={"A": 0.5, "B": 0.5},
            capital=1_000_000,
        )
    analytics.converged = True
    with pytest.raises(ValueError, match="cannot exceed total capital"):
        build_covariance_stress_report(
            analytics,
            weights={"A": 0.6, "B": 0.6},
            capital=1_000_000,
        )

def test_covariance_stress_supports_singular_positive_semidefinite_matrix():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0004},
            "B": {"A": 0.0004, "B": 0.0004},
        },
    )
    result = build_covariance_stress_report(
        analytics,
        weights={"A": 0.5, "B": 0.5},
        capital=2_000_000,
        simulation_count=1_000,
        seed=9,
    )
    assert result.parametric_var > 0
    assert result.monte_carlo_var >= 0
    assert result.simulation_count == 1_000


def test_covariance_stress_rejects_non_positive_semidefinite_matrix():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0001, "B": 0.0002},
            "B": {"A": 0.0002, "B": 0.0001},
        },
    )
    with pytest.raises(ValueError, match="positive semidefinite"):
        build_covariance_stress_report(
            analytics,
            weights={"A": 0.5, "B": 0.5},
            capital=1_000_000,
            simulation_count=1_000,
        )



def test_covariance_stress_preserves_uninvested_cash_without_renormalizing():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    result = build_covariance_stress_report(
        analytics,
        weights={"A": 0.3, "B": 0.2},
        capital=2_000_000,
        simulation_count=1_000,
        seed=11,
    )
    assert result.capital == 2_000_000
    assert result.portfolio_weights == {"A": 0.3, "B": 0.2}
    assert sum(result.portfolio_weights.values()) == pytest.approx(0.5)
    assert result.parametric_var > 0


def test_covariance_stress_rejects_weights_above_total_capital():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    with pytest.raises(ValueError, match="cannot exceed total capital"):
        build_covariance_stress_report(
            analytics,
            weights={"A": 0.7, "B": 0.5},
            capital=1_000_000,
        )



def test_covariance_stress_fails_closed_when_covariance_pair_is_missing():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={"A": {"A": 0.0004}, "B": {"A": 0.0001, "B": 0.0009}},
    )
    with pytest.raises(ValueError, match="cover every analytics asset pair"):
        build_covariance_stress_report(
            analytics,
            weights={"A": 0.3, "B": 0.2},
            capital=2_000_000,
            simulation_count=1_000,
        )



def test_liquidity_haircut_is_added_to_gap_scenario_loss():
    result = evaluate_stress_scenarios(
        {"A": 500_000, "B": -200_000},
        (
            StressScenario(
                "gap_and_illiquidity",
                {"A": -0.05, "B": -0.03},
                {"A": 0.02, "B": 0.03},
            ),
        ),
        capital=2_000_000,
    )[0]
    assert result.liquidity_loss_amount == pytest.approx(16_000)
    assert result.loss_amount == pytest.approx(35_000)


def test_covariance_stress_can_shock_volatility_and_correlation():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    baseline = build_covariance_stress_report(
        analytics,
        weights={"A": 0.5, "B": 0.5},
        capital=2_000_000,
        simulation_count=2_000,
        seed=31,
    )
    stressed = build_covariance_stress_report(
        analytics,
        weights={"A": 0.5, "B": 0.5},
        capital=2_000_000,
        simulation_count=2_000,
        seed=31,
        volatility_multiplier=1.5,
        correlation_stress_fraction=0.75,
    )
    assert stressed.parametric_var > baseline.parametric_var
    assert stressed.parametric_expected_shortfall > baseline.parametric_expected_shortfall
    assert stressed.volatility_multiplier == 1.5
    assert stressed.correlation_stress_fraction == 0.75


def test_covariance_stress_rejects_invalid_volatility_or_correlation_shock():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    with pytest.raises(ValueError, match="volatility multiplier"):
        build_covariance_stress_report(
            analytics, weights={"A": 0.5, "B": 0.5},
            capital=1_000_000, volatility_multiplier=0.9,
        )
    with pytest.raises(ValueError, match="correlation stress fraction"):
        build_covariance_stress_report(
            analytics, weights={"A": 0.5, "B": 0.5},
            capital=1_000_000, correlation_stress_fraction=1.1,
        )



def test_historical_stress_scenarios_use_empirical_asset_downside_tails():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        returns={
            "A": tuple((index - 10) / 10_000 for index in range(100)),
            "B": tuple((index - 20) / 5_000 for index in range(100)),
        },
    )
    scenarios = build_historical_stress_scenarios(
        analytics,
        confidence_levels=(0.95, 0.99),
        liquidity_haircuts={"A": 0.01, "B": 0.02},
    )
    assert [item.name for item in scenarios] == [
        "historical_95pct_marginal_tail",
        "historical_99pct_marginal_tail",
    ]
    assert scenarios[1].shocks["A"] <= scenarios[0].shocks["A"]
    assert scenarios[1].shocks["B"] <= scenarios[0].shocks["B"]
    assert scenarios[0].liquidity_haircuts == {"A": 0.01, "B": 0.02}


def test_historical_stress_rejects_short_or_misaligned_returns():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        returns={"A": (0.0,) * 20, "B": (0.0,) * 19},
    )
    with pytest.raises(ValueError, match="20 aligned historical returns"):
        build_historical_stress_scenarios(analytics)


def test_historical_stress_rejects_invalid_returns_and_haircuts():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        returns={"A": (0.0,) * 20, "B": (0.0,) * 20},
    )
    with pytest.raises(ValueError, match="cannot be below -100%"):
        build_historical_stress_scenarios(
            SimpleNamespace(
                assets=("A", "B"),
                converged=True,
                returns={"A": (-1.1,) + (0.0,) * 19, "B": (0.0,) * 20},
            )
        )
    with pytest.raises(ValueError, match="haircuts must be finite"):
        build_historical_stress_scenarios(
            analytics, liquidity_haircuts={"A": 1.2}
        )



def test_portfolio_risk_attribution_reconciles_euler_var_and_es():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.6, "B": 0.4},
        capital=2_000_000,
        confidence=0.95,
        simulation_count=1_000,
        seed=7,
    )
    report = build_portfolio_risk_attribution(analytics, stress)
    assert sum(report.variance_contribution.values()) == pytest.approx(
        report.total_volatility**2
    )
    assert sum(report.volatility_contribution.values()) == pytest.approx(
        report.total_volatility
    )
    assert sum(report.var_contribution.values()) == pytest.approx(report.total_var)
    assert sum(report.expected_shortfall_contribution.values()) == pytest.approx(
        report.total_expected_shortfall
    )
    assert sum(report.contribution_fraction.values()) == pytest.approx(1.0)
    assert report.correlation_effect_variance == pytest.approx(
        report.total_volatility**2 - report.standalone_variance
    )


def test_portfolio_risk_attribution_rejects_mismatched_stress_assets():
    analytics = SimpleNamespace(
        assets=("A", "B"),
        converged=True,
        covariance={
            "A": {"A": 0.0004, "B": 0.0001},
            "B": {"A": 0.0001, "B": 0.0009},
        },
    )
    stress = build_covariance_stress_report(
        analytics,
        weights={"A": 0.6, "B": 0.4},
        capital=2_000_000,
        simulation_count=1_000,
    )
    from dataclasses import replace
    with pytest.raises(ValueError, match="exactly cover analytics assets"):
        build_portfolio_risk_attribution(
            analytics, replace(stress, portfolio_weights={"A": 1.0})
        )
