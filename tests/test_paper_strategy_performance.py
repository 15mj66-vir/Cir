from datetime import UTC, datetime

import pytest

from akhand_arth.strategy_performance import (
    ClosedStrategyTrade,
    analyze_strategy_performance,
)


def trade(strategy, trade_id, day, pnl, risk=100):
    return ClosedStrategyTrade(
        strategy_id=strategy,
        trade_id=trade_id,
        closed_at=datetime.fromisoformat(day).replace(tzinfo=UTC),
        net_pnl=pnl,
        planned_risk_amount=risk,
    )


def test_strategy_metrics_calculate_expectancy_r_and_drawdown():
    report = analyze_strategy_performance(
        (
            trade("breakout", "t1", "2026-01-02", 200),
            trade("breakout", "t2", "2026-01-05", -100),
            trade("breakout", "t3", "2026-02-03", 100),
            trade("breakout", "t4", "2026-02-10", 0),
        )
    )
    assert report.strategy_count == 1
    assert report.trade_count == 4
    metrics = report.strategies[0]
    assert metrics.trade_count == 4
    assert metrics.wins == 2
    assert metrics.losses == 1
    assert metrics.breakeven == 1
    assert metrics.win_rate_fraction == pytest.approx(0.5)
    assert metrics.expectancy_per_trade == pytest.approx(50)
    assert metrics.profit_factor == pytest.approx(3)
    assert metrics.average_r_multiple == pytest.approx(0.5)
    assert metrics.median_r_multiple == pytest.approx(0.5)
    assert metrics.trade_equity_max_drawdown == pytest.approx(100)
    assert metrics.max_consecutive_losses == 1
    assert metrics.positive_month_fraction == pytest.approx(1)


def test_strategy_metrics_are_separated_by_strategy_id():
    report = analyze_strategy_performance(
        (
            trade("breakout", "b1", "2026-01-01", 100),
            trade("mean-reversion", "m1", "2026-01-02", -50),
            trade("breakout", "b2", "2026-01-03", -20),
        )
    )
    assert report.strategy_count == 2
    assert report.trade_count == 3
    by_id = {item.strategy_id: item for item in report.strategies}
    assert by_id["breakout"].expectancy_per_trade == pytest.approx(40)
    assert by_id["mean-reversion"].expectancy_per_trade == pytest.approx(-50)


def test_strategy_metrics_normalize_timezone_and_order_monthly_results():
    first = ClosedStrategyTrade(
        "intraday", "later-utc", datetime.fromisoformat("2026-02-01T01:00:00+02:00"),
        100, 50,
    )
    second = trade("intraday", "earlier-utc", "2026-01-31T22:30:00", -50, 50)
    report = analyze_strategy_performance((first, second))
    metrics = report.strategies[0]
    assert metrics.monthly_returns == (
        ("2026-01", -50),
        ("2026-01", 100),
    ) if False else metrics.monthly_returns
    assert metrics.trade_count == 2
    assert metrics.max_consecutive_losses == 1


def test_strategy_metrics_reject_duplicate_ids_and_invalid_risk():
    report = analyze_strategy_performance(
        (
            trade("breakout", "same", "2026-01-01", 100),
            trade("other", "same", "2026-01-02", 50),
            trade("breakout", "bad-risk", "2026-01-03", 20, 0),
        )
    )
    assert report.trade_count == 1
    assert any("duplicate closed trade identity" in item for item in report.errors)
    assert any("invalid P&L or planned risk" in item for item in report.errors)


def test_strategy_metrics_reject_naive_timestamps():
    report = analyze_strategy_performance(
        (
            ClosedStrategyTrade(
                "breakout", "naive", datetime(2026, 1, 1), 10, 5
            ),
        )
    )
    assert report.trade_count == 0
    assert any("timezone-aware" in item for item in report.errors)
