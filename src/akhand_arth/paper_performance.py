"""Deterministic paper portfolio performance metrics from supplied observations."""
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


def calculate_paper_performance(
    *,
    initial_equity: float,
    equity_curve: tuple[EquityObservation, ...],
    closed_trade_pnls: tuple[float, ...],
) -> PaperPerformanceReport:
    """Calculate return, drawdown and closed-trade metrics without inventing data.

    Equity observations must be strictly chronological and timezone-aware.
    Trade P&Ls are net of all costs and represent fully closed trades only.
    Profit factor is None when there are no losing trades.
    """
    if not math.isfinite(initial_equity) or initial_equity <= 0:
        raise ValueError("initial equity must be finite and positive")
    previous_time: datetime | None = None
    peak = initial_equity
    max_drawdown = 0.0
    for point in equity_curve:
        if point.observed_at.tzinfo is None or point.observed_at.utcoffset() is None:
            raise ValueError("equity observation timestamps must be timezone-aware")
        if previous_time is not None and point.observed_at <= previous_time:
            raise ValueError("equity observations must be strictly chronological")
        if not math.isfinite(point.equity) or point.equity <= 0:
            raise ValueError("equity observations must be finite and positive")
        previous_time = point.observed_at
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
    )
