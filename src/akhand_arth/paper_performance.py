"""Deterministic paper portfolio performance and benchmark metrics."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class EquityObservation:
    observed_at: datetime
    equity: float


@dataclass(frozen=True)
class PaperPerformanceReport:
    initial_equity: float
    ending_equity: float
    total_return_fraction: float
    max_drawdown_fraction: float
    observation_count: int
    closed_trade_count: int
    win_rate_fraction: float | None
    profit_factor: float | None
    gross_profit: float
    gross_loss: float
    average_win: float | None
    average_loss: float | None
    sharpe_ratio: float | None
    sortino_ratio: float | None
    calmar_ratio: float | None
    benchmark_return_fraction: float | None
    excess_return_fraction: float | None
    daily_returns: tuple[float, ...]
    weekly_returns: tuple[float, ...]
    monthly_returns: tuple[float, ...]


def _period_returns(
    equity_points: tuple[EquityObservation, ...],
    initial_equity: float,
    *,
    period: str,
) -> tuple[float, ...]:
    if not equity_points:
        return ()
    buckets: dict[tuple[int, ...], float] = {}
    for point in equity_points:
        local = point.observed_at
        if period == "daily":
            key = (local.year, local.month, local.day)
        elif period == "weekly":
            iso = local.isocalendar()
            key = (iso.year, iso.week)
        else:
            key = (local.year, local.month)
        buckets[key] = point.equity
    result: list[float] = []
    previous = initial_equity
    for closing_equity in buckets.values():
        result.append(closing_equity / previous - 1.0)
        previous = closing_equity
    return tuple(result)


def calculate_paper_performance(
    *,
    initial_equity: float,
    equity_curve: tuple[EquityObservation, ...],
    closed_trade_pnls: tuple[float, ...],
    benchmark_curve: tuple[EquityObservation, ...] | None = None,
    annual_risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> PaperPerformanceReport:
    """Calculate returns, drawdown, risk ratios and closed-trade metrics.

    All curves must be strictly chronological and timezone-aware. Sharpe and
    Sortino use observation-to-observation returns and assume the supplied
    observation cadence matches periods_per_year. Benchmark observations are
    compared only when their timestamps exactly match the strategy curve.
    """
    if not math.isfinite(initial_equity) or initial_equity <= 0:
        raise ValueError("initial equity must be finite and positive")
    if not math.isfinite(annual_risk_free_rate) or annual_risk_free_rate < 0:
        raise ValueError("annual risk-free rate must be finite and non-negative")
    if (
        isinstance(periods_per_year, bool)
        or not isinstance(periods_per_year, int)
        or periods_per_year <= 0
    ):
        raise ValueError("periods per year must be a positive integer")
    previous_time: datetime | None = None
    peak = initial_equity
    max_drawdown = 0.0
    previous_equity = initial_equity
    returns: list[float] = []
    for point in equity_curve:
        if point.observed_at.tzinfo is None or point.observed_at.utcoffset() is None:
            raise ValueError("equity observation timestamps must be timezone-aware")
        if previous_time is not None and point.observed_at <= previous_time:
            raise ValueError("equity observations must be strictly chronological")
        if not math.isfinite(point.equity) or point.equity <= 0:
            raise ValueError("equity observations must be finite and positive")
        previous_time = point.observed_at
        returns.append(point.equity / previous_equity - 1.0)
        previous_equity = point.equity
        peak = max(peak, point.equity)
        max_drawdown = max(max_drawdown, (peak - point.equity) / peak)

    if any(not math.isfinite(pnl) for pnl in closed_trade_pnls):
        raise ValueError("closed trade P&Ls must be finite")
    ending_equity = equity_curve[-1].equity if equity_curve else initial_equity
    wins = [pnl for pnl in closed_trade_pnls if pnl > 0]
    losses = [pnl for pnl in closed_trade_pnls if pnl < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    trade_count = len(closed_trade_pnls)
    period_rf = (1.0 + annual_risk_free_rate) ** (1.0 / periods_per_year) - 1.0
    excess = [value - period_rf for value in returns]
    sharpe: float | None = None
    sortino: float | None = None
    if len(excess) >= 2:
        mean_excess = sum(excess) / len(excess)
        variance = sum((value - mean_excess) ** 2 for value in excess) / (len(excess) - 1)
        deviation = math.sqrt(variance)
        if deviation > 0:
            sharpe = mean_excess / deviation * math.sqrt(periods_per_year)
        downside = [min(value, 0.0) ** 2 for value in excess]
        downside_deviation = math.sqrt(sum(downside) / len(downside))
        if downside_deviation > 0:
            sortino = mean_excess / downside_deviation * math.sqrt(periods_per_year)

    calmar: float | None = None
    if max_drawdown > 0 and equity_curve:
        elapsed_days = (
            equity_curve[-1].observed_at - equity_curve[0].observed_at
        ).total_seconds() / 86_400
        if elapsed_days > 0 and ending_equity > 0:
            annualized_return = (
                (ending_equity / initial_equity) ** (365.25 / elapsed_days) - 1.0
            )
            calmar = annualized_return / max_drawdown

    benchmark_return: float | None = None
    excess_return: float | None = None
    if benchmark_curve is not None:
        benchmark = {point.observed_at: point.equity for point in benchmark_curve}
        if any(
            point.observed_at.tzinfo is None or point.observed_at.utcoffset() is None
            or not math.isfinite(point.equity) or point.equity <= 0
            for point in benchmark_curve
        ):
            raise ValueError("benchmark observations must be aware and positive")
        if any(
            benchmark_curve[i].observed_at >= benchmark_curve[i + 1].observed_at
            for i in range(len(benchmark_curve) - 1)
        ):
            raise ValueError("benchmark observations must be strictly chronological")
        if equity_curve and (
            equity_curve[0].observed_at not in benchmark
            or equity_curve[-1].observed_at not in benchmark
        ):
            raise ValueError("benchmark must match strategy start and end timestamps")
        if equity_curve:
            benchmark_start = benchmark[equity_curve[0].observed_at]
            benchmark_end = benchmark[equity_curve[-1].observed_at]
            benchmark_return = benchmark_end / benchmark_start - 1.0
            excess_return = (ending_equity / initial_equity - 1.0) - benchmark_return

    return PaperPerformanceReport(
        initial_equity=initial_equity,
        ending_equity=ending_equity,
        total_return_fraction=(ending_equity - initial_equity) / initial_equity,
        max_drawdown_fraction=max_drawdown,
        observation_count=len(equity_curve),
        closed_trade_count=trade_count,
        win_rate_fraction=(len(wins) / trade_count) if trade_count else None,
        profit_factor=(gross_profit / gross_loss) if gross_loss else None,
        gross_profit=gross_profit,
        gross_loss=gross_loss,
        average_win=(gross_profit / len(wins)) if wins else None,
        average_loss=(sum(losses) / len(losses)) if losses else None,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        calmar_ratio=calmar,
        benchmark_return_fraction=benchmark_return,
        excess_return_fraction=excess_return,
        daily_returns=_period_returns(equity_curve, initial_equity, period="daily"),
        weekly_returns=_period_returns(equity_curve, initial_equity, period="weekly"),
        monthly_returns=_period_returns(equity_curve, initial_equity, period="monthly"),
    )
