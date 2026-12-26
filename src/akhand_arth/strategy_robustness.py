"""Fold-level robustness summaries for chronological walk-forward evidence.

This module compares per-fold net-return metrics without treating fold count as
independent statistical proof. It does not rank or promote strategies.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from .strategy_performance import calculate_strategy_performance


def _timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be timezone-aware ISO-8601 text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be timezone-aware ISO-8601 text") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware ISO-8601 text")
    return parsed


def summarize_walk_forward_robustness(
    folds: Sequence[dict[str, Any]],
    *,
    periods_per_year: int | None = None,
) -> dict[str, Any]:
    """Summarize chronological, non-overlapping test folds using net returns.

    Each fold supplies a unique fold_id, timezone-aware test_start/test_end,
    and ordered net_returns. Fold dates must be strictly chronological and
    non-overlapping. Gaps are allowed for embargo periods.
    """
    if isinstance(folds, (str, bytes)) or not isinstance(folds, Sequence):
        raise ValueError("folds must be a sequence of fold objects")
    if not folds:
        raise ValueError("at least one walk-forward fold is required")

    seen: set[str] = set()
    evaluated: list[dict[str, Any]] = []
    previous_end: datetime | None = None

    for fold in folds:
        if not isinstance(fold, dict):
            raise ValueError("each fold must be an object")
        fold_id = fold.get("fold_id")
        if not isinstance(fold_id, str) or not fold_id.strip():
            raise ValueError("fold_id must be non-empty text")
        if fold_id in seen:
            raise ValueError(f"duplicate fold_id: {fold_id}")
        seen.add(fold_id)

        start = _timestamp(fold.get("test_start"), "test_start")
        end = _timestamp(fold.get("test_end"), "test_end")
        if end <= start:
            raise ValueError("test_end must be after test_start")
        if previous_end is not None and start < previous_end:
            raise ValueError("walk-forward test folds must not overlap or go backwards")
        previous_end = end

        metrics = calculate_strategy_performance(
            fold.get("net_returns"), periods_per_year=periods_per_year
        )
        evaluated.append(
            {
                "fold_id": fold_id,
                "test_start": start.isoformat(),
                "test_end": end.isoformat(),
                "metrics": metrics,
            }
        )

    returns = [item["metrics"]["cumulative_net_return"] for item in evaluated]
    expectancy = [item["metrics"]["mean_net_return"] for item in evaluated]
    positive = sum(value > 0 for value in returns)
    return {
        "fold_count": len(evaluated),
        "positive_cumulative_return_fold_fraction": positive / len(evaluated),
        "median_fold_cumulative_return": statistics.median(returns),
        "mean_fold_cumulative_return": statistics.fmean(returns),
        "fold_return_dispersion_sample_std": (
            statistics.stdev(returns) if len(returns) > 1 else None
        ),
        "worst_fold_cumulative_return": min(returns),
        "best_fold_cumulative_return": max(returns),
        "median_fold_mean_net_return": statistics.median(expectancy),
        "worst_fold_maximum_drawdown": max(
            item["metrics"]["maximum_drawdown"] for item in evaluated
        ),
        "folds": evaluated,
        "promotion_decision": "not_provided",
        "limitations": [
            "folds are not assumed to be statistically independent",
            "positive fold fraction is descriptive, not a significance test",
            "results inherit supplied data, cost, execution and fold-design assumptions",
            "no strategy ranking or automatic promotion is performed",
        ],
    }
