import pytest

from akhand_arth.options_risk import (
    RiskBudget,
    size_defined_risk_position,
    stress_pnl,
)


def test_budget_and_sizing_apply_buffer_and_costs():
    budget = RiskBudget(capital=2_000_000, risk_fraction=0.005)
    assert budget.amount == 10_000
    result = size_defined_risk_position(
        budget,
        max_loss_per_contract=2_000,
        estimated_cost_per_contract=100,
        safety_buffer_fraction=0.10,
    )
    assert result.contracts == 4
    assert result.total_planned_risk == 8_400


def test_sizing_returns_zero_when_budget_too_small():
    result = size_defined_risk_position(RiskBudget(100_000), 1_000)
    assert result.contracts == 0


def test_invalid_risk_fraction_rejected():
    with pytest.raises(ValueError):
        RiskBudget(1_000_000, 0.01)


def test_stress_pnl_deducts_costs():
    assert stress_pnl(1000, -300, -200, 100, 50) == 350


def test_negative_cost_rejected():
    with pytest.raises(ValueError):
        stress_pnl(100, 0, 0, -1)


@pytest.mark.parametrize("capital", [float("nan"), float("inf")])
def test_non_finite_capital_rejected(capital):
    with pytest.raises(ValueError):
        RiskBudget(capital)


@pytest.mark.parametrize("max_loss", [float("nan"), float("inf")])
def test_non_finite_max_loss_rejected(max_loss):
    with pytest.raises(ValueError):
        size_defined_risk_position(RiskBudget(100_000), max_loss)


def test_non_finite_stress_inputs_rejected():
    with pytest.raises(ValueError, match="finite"):
        stress_pnl(float("nan"), 0, 0, 0)
