import pytest

from akhand_arth.portfolio_stress import StressScenario, evaluate_stress_scenarios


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
