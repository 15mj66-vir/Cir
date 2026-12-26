from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.paper_performance import (
    EquityObservation,
    calculate_paper_performance,
)


def test_performance_report_calculates_return_drawdown_and_trade_metrics():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    curve = (
        EquityObservation(start, 100_000),
        EquityObservation(start + timedelta(days=1), 110_000),
        EquityObservation(start + timedelta(days=2), 99_000),
        EquityObservation(start + timedelta(days=3), 105_000),
    )
    report = calculate_paper_performance(
        initial_equity=100_000,
        equity_curve=curve,
        closed_trade_pnls=(500, -200, 300, -100),
    )
    assert report.ending_equity == 105_000
    assert report.total_return_fraction == pytest.approx(0.05)
    assert report.max_drawdown_fraction == pytest.approx(0.10)
    assert report.closed_trade_count == 4
    assert report.win_rate_fraction == pytest.approx(0.5)
    assert report.profit_factor == pytest.approx(800 / 300)
    assert report.average_win == pytest.approx(400)
    assert report.average_loss == pytest.approx(-150)


def test_performance_report_handles_no_closed_trades_or_no_losses():
    report = calculate_paper_performance(
        initial_equity=10_000,
        equity_curve=(),
        closed_trade_pnls=(100, 200),
    )
    assert report.total_return_fraction == 0
    assert report.max_drawdown_fraction == 0
    assert report.win_rate_fraction == 1
    assert report.profit_factor is None
    assert report.average_loss is None


def test_performance_rejects_unsorted_or_naive_equity_observations():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="strictly chronological"):
        calculate_paper_performance(
            initial_equity=10_000,
            equity_curve=(
                EquityObservation(start, 10_000),
                EquityObservation(start, 9_000),
            ),
            closed_trade_pnls=(),
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        calculate_paper_performance(
            initial_equity=10_000,
            equity_curve=(EquityObservation(datetime(2026, 12, 1), 10_000),),
            closed_trade_pnls=(),
        )


def test_performance_adds_risk_adjusted_and_benchmark_metrics():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    curve = (
        EquityObservation(start, 100_000),
        EquityObservation(start + timedelta(days=1), 102_000),
        EquityObservation(start + timedelta(days=2), 99_000),
        EquityObservation(start + timedelta(days=3), 104_000),
    )
    benchmark = (
        EquityObservation(start, 100_000),
        EquityObservation(start + timedelta(days=3), 101_000),
    )
    report = calculate_paper_performance(
        initial_equity=100_000,
        equity_curve=curve,
        closed_trade_pnls=(500, -200),
        benchmark_curve=benchmark,
        annual_risk_free_rate=0.02,
        periods_per_year=252,
    )
    assert report.sharpe_ratio is not None
    assert report.sortino_ratio is not None
    assert report.calmar_ratio is not None
    assert report.benchmark_return_fraction == pytest.approx(0.01)
    assert report.excess_return_fraction == pytest.approx(0.03)
    assert len(report.daily_returns) == 4
    assert len(report.weekly_returns) == 1
    assert len(report.monthly_returns) == 1


def test_performance_rejects_benchmark_timestamp_mismatch():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    curve = (
        EquityObservation(start, 10_000),
        EquityObservation(start + timedelta(days=1), 10_100),
    )
    benchmark = (
        EquityObservation(start, 10_000),
        EquityObservation(start + timedelta(days=2), 10_200),
    )
    with pytest.raises(ValueError, match="benchmark must match"):
        calculate_paper_performance(
            initial_equity=10_000,
            equity_curve=curve,
            closed_trade_pnls=(),
            benchmark_curve=benchmark,
        )
