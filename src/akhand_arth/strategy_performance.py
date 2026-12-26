"""Strategy-level performance intelligence from explicitly supplied closed trades."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import median


@dataclass(frozen=True)
class ClosedStrategyTrade:
    strategy_id: str
    trade_id: str
    closed_at: datetime
    net_pnl: float
    planned_risk_amount: float


@dataclass(frozen=True)
class StrategyPerformanceMetrics:
    strategy_id: str
    trade_count: int
    wins: int
    losses: int
    breakeven: int
    win_rate_fraction: float
    expectancy_per_trade: float
    gross_profit: float
    gross_loss: float
    profit_factor: float | None
    average_win: float | None
    average_loss: float | None
    average_r_multiple: float
    median_r_multiple: float
    max_consecutive_losses: int
    trade_equity_max_drawdown: float
    positive_month_fraction: float
    monthly_returns: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class StrategyPerformanceReport:
    strategy_count: int
    trade_count: int
    strategies: tuple[StrategyPerformanceMetrics, ...]
    errors: tuple[str, ...]


def analyze_strategy_performance(
    trades: tuple[ClosedStrategyTrade, ...],
) -> StrategyPerformanceReport:
    """Calculate comparable trade metrics per strategy, using caller risk.

    P&L must already be net of recorded trading costs. R-multiples use each
    trade's supplied planned risk amount; missing/zero risk is rejected.
    Trade-equity drawdown is the peak-to-trough decline of cumulative realized
    P&L starting from zero, not portfolio-equity drawdown.
    """
    grouped: dict[str, list[tuple[datetime, ClosedStrategyTrade]]] = {}
    errors: list[str] = []
    seen_ids: set[str] = set()
    for trade in trades:
        if not trade.strategy_id.strip() or not trade.trade_id.strip():
            errors.append("strategy and trade identities cannot be blank")
            continue
        if trade.trade_id in seen_ids:
            errors.append(f"duplicate closed trade identity: {trade.trade_id}")
            continue
        seen_ids.add(trade.trade_id)
        if trade.closed_at.tzinfo is None or trade.closed_at.utcoffset() is None:
            errors.append(
                f"closed trade timestamp must be timezone-aware: {trade.trade_id}"
            )
            continue
        if (
            not math.isfinite(trade.net_pnl)
            or not math.isfinite(trade.planned_risk_amount)
            or trade.planned_risk_amount <= 0
        ):
            errors.append(f"invalid P&L or planned risk amount: {trade.trade_id}")
            continue
        grouped.setdefault(trade.strategy_id, []).append(
            (trade.closed_at.astimezone(UTC), trade)
        )

    results: list[StrategyPerformanceMetrics] = []
    for strategy_id, items in sorted(grouped.items()):
        items.sort(key=lambda item: (item[0], item[1].trade_id))
        pnls = [trade.net_pnl for _, trade in items]
        r_values = [
            trade.net_pnl / trade.planned_risk_amount for _, trade in items
        ]
        wins = [pnl for pnl in pnls if pnl > 0]
        losses = [pnl for pnl in pnls if pnl < 0]
        breakeven = sum(pnl == 0 for pnl in pnls)
        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        peak = 0.0
        cumulative = 0.0
        max_drawdown = 0.0
        loss_streak = 0
        max_loss_streak = 0
        monthly: dict[str, float] = {}
        for (closed_at, _), pnl in zip(items, pnls, strict=True):
            cumulative += pnl
            peak = max(peak, cumulative)
            max_drawdown = max(max_drawdown, peak - cumulative)
            if pnl < 0:
                loss_streak += 1
                max_loss_streak = max(max_loss_streak, loss_streak)
            else:
                loss_streak = 0
            month = closed_at.strftime("%Y-%m")
            monthly[month] = monthly.get(month, 0.0) + pnl
        monthly_returns = tuple(sorted(monthly.items()))
        positive_months = sum(value > 0 for value in monthly.values())
        results.append(
            StrategyPerformanceMetrics(
                strategy_id=strategy_id,
                trade_count=len(pnls),
                wins=len(wins),
                losses=len(losses),
                breakeven=breakeven,
                win_rate_fraction=len(wins) / len(pnls),
                expectancy_per_trade=sum(pnls) / len(pnls),
                gross_profit=gross_profit,
                gross_loss=gross_loss,
                profit_factor=(gross_profit / gross_loss) if gross_loss else None,
                average_win=(gross_profit / len(wins)) if wins else None,
                average_loss=(sum(losses) / len(losses)) if losses else None,
                average_r_multiple=sum(r_values) / len(r_values),
                median_r_multiple=median(r_values),
                max_consecutive_losses=max_loss_streak,
                trade_equity_max_drawdown=max_drawdown,
                positive_month_fraction=(
                    positive_months / len(monthly) if monthly else 0.0
                ),
                monthly_returns=monthly_returns,
            )
        )
    return StrategyPerformanceReport(
        strategy_count=len(results),
        trade_count=sum(item.trade_count for item in results),
        strategies=tuple(results),
        errors=tuple(errors),
    )
