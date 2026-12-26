"""Cost-aware descriptive metrics for an ordered net-return series.

These statistics describe supplied observations. They do not establish a
repeatable edge, validate data provenance, or authorize strategy promotion.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from typing import Any


def calculate_strategy_performance(
    net_returns: Sequence[float],
    *,
    periods_per_year: int | None = None,
) -> dict[str, Any]:
    """Calculate trade-level metrics from chronological net returns.

    Returns must be decimal returns after all modeled costs (e.g. 0.01 = +1%).
    Maximum drawdown uses the compounded ordered equity curve. Sharpe uses the
    sample standard deviation; Sortino uses downside deviation against a zero
    minimum acceptable return. Annualized ratios are omitted unless the caller
    supplies a defensible periods_per_year for the observation frequency.
    """
    if isinstance(net_returns, (str, bytes)) or not isinstance(net_returns, Sequence):
        raise ValueError("net_returns must be a sequence of numeric returns")
    values = tuple(net_returns)
    if not values:
        raise ValueError("net_returns must contain at least one observation")
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("returns must be numeric")
        if not math.isfinite(value):
            raise ValueError("returns must be finite")
        if value <= -1.0:
            raise ValueError("each return must be greater than -100%")

    if periods_per_year is not None and (
        isinstance(periods_per_year, bool)
        or not isinstance(periods_per_year, int)
        or periods_per_year <= 0
    ):
        raise ValueError("periods_per_year must be a positive integer")

    count = len(values)
    gains = sum(value for value in values if value > 0)
    losses = -sum(value for value in values if value < 0)
    wins = sum(value > 0 for value in values)
    mean_return = statistics.fmean(values)

    equity = 1.0
    peak = 1.0
    max_drawdown = 0.0
    for value in values:
        equity *= 1.0 + value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak)

    sample_std = statistics.stdev(values) if count > 1 else None
    downside_deviation = math.sqrt(
        sum(min(value, 0.0) ** 2 for value in values) / count
    )
    sharpe = mean_return / sample_std if sample_std else None
    sortino = mean_return / downside_deviation if downside_deviation else None

    result: dict[str, Any] = {
        "observations": count,
        "win_rate": wins / count,
        "mean_net_return": mean_return,
        "cumulative_net_return": equity - 1.0,
        "profit_factor": gains / losses if losses else (None if gains else 0.0),
        "gross_profit_return_sum": gains,
        "gross_loss_return_abs_sum": losses,
        "sample_return_std": sample_std,
        "downside_deviation_zero_mar": downside_deviation,
        "sharpe_per_observation": sharpe,
        "sortino_per_observation": sortino,
        "maximum_drawdown": max_drawdown,
        "annualized_sharpe": (
            sharpe * math.sqrt(periods_per_year)
            if sharpe is not None and periods_per_year is not None
            else None
        ),
        "annualized_sortino": (
            sortino * math.sqrt(periods_per_year)
            if sortino is not None and periods_per_year is not None
            else None
        ),
        "annualization_periods_per_year": periods_per_year,
        "cost_basis": "caller_supplied_net_returns_after_modeled_costs",
        "promotion_decision": "not_provided",
    }
    return result
