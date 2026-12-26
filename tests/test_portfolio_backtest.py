from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.portfolio_analytics import PriceObservation
from akhand_arth.portfolio_backtest import backtest_buy_and_hold


def series(values):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        PriceObservation(start + timedelta(days=i), value)
        for i, value in enumerate(values)
    ]


def test_buy_and_hold_equity_curve_and_drifted_weights():
    result = backtest_buy_and_hold(
        {"A": series([100, 110, 121]), "B": series([100, 100, 90])},
        {"A": 0.5, "B": 0.5},
        initial_capital=1_000_000,
    )
    assert result.equity_curve == pytest.approx((1_000_000, 1_050_000, 1_055_000))
    assert result.portfolio_return == pytest.approx(0.055)
    assert len(result.timestamps) == 3
    assert result.sharpe_ratio is None
    assert result.benchmark_return is None


def test_benchmark_and_sharpe_only_when_explicitly_supplied():
    result = backtest_buy_and_hold(
        {"A": series([100, 102, 104]), "B": series([100, 101, 103])},
        {"A": 0.6, "B": 0.4},
        initial_capital=100_000,
        risk_free_period_return=0.0001,
        benchmark_prices=series([100, 101, 102]),
    )
    assert result.benchmark_return == pytest.approx(0.02)
    assert result.sharpe_ratio is not None


def test_missing_timestamps_are_intersected_without_forward_fill():
    a = series([100, 101, 102, 103])
    b = [a[0], a[2], a[3]]
    b_prices = [
        PriceObservation(item.timestamp, price)
        for item, price in zip(b, (100, 102, 104), strict=True)
    ]
    result = backtest_buy_and_hold(
        {"A": a, "B": b_prices},
        {"A": 0.5, "B": 0.5},
        initial_capital=100_000,
    )
    assert len(result.timestamps) == 3


def test_insufficient_common_timestamps_rejected():
    with pytest.raises(ValueError, match="three common timestamps"):
        backtest_buy_and_hold(
            {"A": series([100, 101, 102]), "B": series([100, 101])[1:]},
            {"A": 0.5, "B": 0.5},
            initial_capital=100_000,
        )


def test_invalid_weights_and_asset_universe_rejected():
    with pytest.raises(ValueError, match="same assets"):
        backtest_buy_and_hold(
            {"A": series([100, 101, 102]), "B": series([100, 101, 102])},
            {"A": 1.0},
            initial_capital=100_000,
        )
    with pytest.raises(ValueError, match="non-negative"):
        backtest_buy_and_hold(
            {"A": series([100, 101, 102]), "B": series([100, 101, 102])},
            {"A": 1.1, "B": -0.1},
            initial_capital=100_000,
        )


def test_benchmark_alignment_must_be_exact():
    with pytest.raises(ValueError, match="exactly match"):
        backtest_buy_and_hold(
            {"A": series([100, 101, 102]), "B": series([100, 101, 102])},
            {"A": 0.5, "B": 0.5},
            initial_capital=100_000,
            benchmark_prices=series([100, 101]),
        )
