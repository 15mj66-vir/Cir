import pytest

from akhand_arth.performance_attribution import attribute_portfolio_performance


def test_asset_contributions_reconcile_to_portfolio_return():
    result = attribute_portfolio_performance(
        {"NIFTY": 0.02, "BANK": -0.01, "IT": 0.03},
        {"NIFTY": 0.5, "BANK": 0.3, "IT": 0.2},
    )
    assert result.asset_contributions == pytest.approx(
        {"NIFTY": 0.01, "BANK": -0.003, "IT": 0.006}
    )
    assert result.portfolio_return == pytest.approx(0.013)
    assert result.benchmark_return is None
    assert result.active_return is None


def test_benchmark_relative_active_return_requires_explicit_benchmark():
    result = attribute_portfolio_performance(
        {"A": 0.04, "B": 0.02},
        {"A": 0.6, "B": 0.4},
        benchmark_return=0.025,
    )
    assert result.portfolio_return == pytest.approx(0.032)
    assert result.active_return == pytest.approx(0.007)


def test_missing_asset_return_or_weight_is_not_filled():
    with pytest.raises(ValueError, match="exactly the same assets"):
        attribute_portfolio_performance(
            {"A": 0.02, "B": 0.01}, {"A": 1.0}
        )


def test_invalid_weights_returns_and_benchmark_are_rejected():
    with pytest.raises(ValueError, match="sum to one"):
        attribute_portfolio_performance({"A": 0.02}, {"A": 0.8})
    with pytest.raises(ValueError, match="non-negative"):
        attribute_portfolio_performance({"A": 0.02, "B": 0.01}, {"A": 1.1, "B": -0.1})
    with pytest.raises(ValueError, match="below -100%"):
        attribute_portfolio_performance({"A": -1.1}, {"A": 1.0})
    with pytest.raises(ValueError, match="benchmark return"):
        attribute_portfolio_performance(
            {"A": 0.02}, {"A": 1.0}, benchmark_return=float("nan")
        )
