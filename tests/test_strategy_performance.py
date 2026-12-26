import math

import pytest

from akhand_arth.strategy_performance import calculate_strategy_performance


def test_calculates_net_trade_metrics_and_compounded_drawdown():
    result = calculate_strategy_performance(
        (0.10, -0.05, 0.02, -0.10),
        periods_per_year=252,
    )

    assert result["observations"] == 4
    assert result["win_rate"] == pytest.approx(0.5)
    assert result["mean_net_return"] == pytest.approx(-0.0075)
    assert result["cumulative_net_return"] == pytest.approx(
        1.10 * 0.95 * 1.02 * 0.90 - 1.0
    )
    assert result["profit_factor"] == pytest.approx(0.12 / 0.15)
    assert result["maximum_drawdown"] == pytest.approx(
        1.0 - (1.10 * 0.95 * 1.02 * 0.90) / 1.10
    )
    assert result["annualization_periods_per_year"] == 252
    assert result["annualized_sharpe"] == pytest.approx(
        result["sharpe_per_observation"] * math.sqrt(252)
    )
    assert result["promotion_decision"] == "not_provided"


def test_profit_factor_is_none_when_no_losses_and_zero_when_no_trades_win():
    no_losses = calculate_strategy_performance((0.01, 0.02))
    no_gains = calculate_strategy_performance((-0.01, -0.02))

    assert no_losses["profit_factor"] is None
    assert no_gains["profit_factor"] == 0.0
    assert no_losses["maximum_drawdown"] == 0.0


def test_zero_variance_and_single_observation_ratios_are_not_fabricated():
    same_returns = calculate_strategy_performance((0.01, 0.01))
    single = calculate_strategy_performance((0.01,))

    assert same_returns["sample_return_std"] == 0.0
    assert same_returns["sharpe_per_observation"] is None
    assert single["sample_return_std"] is None
    assert single["sharpe_per_observation"] is None
    assert single["annualized_sharpe"] is None


def test_sortino_is_unavailable_without_downside_observations():
    result = calculate_strategy_performance((0.01, 0.02, 0.03))

    assert result["downside_deviation_zero_mar"] == 0.0
    assert result["sortino_per_observation"] is None
    assert result["annualized_sortino"] is None


@pytest.mark.parametrize(
    "values, message",
    [
        ([], "at least one observation"),
        ("0.1", "sequence of numeric returns"),
        ((True,), "returns must be numeric"),
        (("0.1",), "returns must be numeric"),
        ((float("nan"),), "returns must be finite"),
        ((float("inf"),), "returns must be finite"),
        ((-1.0,), "greater than -100%"),
        ((-1.1,), "greater than -100%"),
    ],
)
def test_rejects_invalid_return_series(values, message):
    with pytest.raises(ValueError, match=message):
        calculate_strategy_performance(values)


@pytest.mark.parametrize("periods", [0, -1, True, 1.5, "252"])
def test_rejects_invalid_annualization_frequency(periods):
    with pytest.raises(ValueError, match="periods_per_year must be a positive integer"):
        calculate_strategy_performance((0.01, -0.01), periods_per_year=periods)


def test_annualization_is_not_assumed_when_frequency_is_missing():
    result = calculate_strategy_performance((0.02, -0.01, 0.03))

    assert result["annualized_sharpe"] is None
    assert result["annualized_sortino"] is None
    assert result["annualization_periods_per_year"] is None
