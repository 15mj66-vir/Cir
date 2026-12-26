"""Daily cross-asset correlation, covariance and rolling relationship diagnostics."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from math import sqrt
from statistics import mean


def _pearson(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("correlation requires paired observations")
    mean_x, mean_y = mean(x), mean(y)
    deviations_x = [value - mean_x for value in x]
    deviations_y = [value - mean_y for value in y]
    sum_x = sum(value * value for value in deviations_x)
    sum_y = sum(value * value for value in deviations_y)
    if sum_x <= 0 or sum_y <= 0:
        raise ValueError("correlation is undefined for a constant series")
    numerator = sum(
        left * right
        for left, right in zip(deviations_x, deviations_y, strict=True)
    )
    return numerator / sqrt(sum_x * sum_y)


def _ranks(values: Sequence[float]) -> list[float]:
    ordered = sorted(enumerate(values), key=lambda item: item[1])
    result = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][1] == ordered[start][1]:
            end += 1
        average_rank = (start + 1 + end) / 2.0
        for index in range(start, end):
            result[ordered[index][0]] = average_rank
        start = end
    return result


def correlation(
    x: Sequence[float], y: Sequence[float], method: str = "pearson"
) -> float:
    if method == "pearson":
        return _pearson(x, y)
    if method == "spearman":
        return _pearson(_ranks(x), _ranks(y))
    raise ValueError("method must be pearson or spearman")


def covariance(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("covariance requires paired observations")
    mean_x, mean_y = mean(x), mean(y)
    cross_products = sum(
        (left - mean_x) * (right - mean_y)
        for left, right in zip(x, y, strict=True)
    )
    return cross_products / (len(x) - 1)


def ewma_covariance(
    x: Sequence[float], y: Sequence[float], decay: float = 0.94
) -> float:
    """Exponentially weighted covariance, with larger weights on recent observations."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("EWMA covariance requires paired observations")
    if not 0 < decay < 1:
        raise ValueError("decay must be between 0 and 1")
    weights = [decay ** (len(x) - 1 - index) for index in range(len(x))]
    total_weight = sum(weights)
    mean_x = sum(\n        weight * value for weight, value in zip(weights, x, strict=True)\n    ) / total_weight
    mean_y = sum(\n        weight * value for weight, value in zip(weights, y, strict=True)\n    ) / total_weight
    return sum(
        weight * (left - mean_x) * (right - mean_y)
        for weight, left, right in zip(weights, x, y, strict=True)
    ) / total_weight


@dataclass(frozen=True)
class CorrelationReport:
    symbols: tuple[str, ...]
    observation_dates: tuple[date, ...]
    pearson: dict[str, dict[str, float]]
    spearman: dict[str, dict[str, float]]
    covariance_daily: dict[str, dict[str, float]]
    rolling_pearson: dict[int, dict[str, dict[str, float]]]
    ewma_covariance_daily: dict[str, dict[str, float]]

    @property
    def covariance_matrix(self) -> list[list[float]]:
        """Return covariance in the same sorted order as the symbols."""
        return [
            [self.covariance_daily[left][right] for right in self.symbols]
            for left in self.symbols
        ]


def build_correlation_report(
    panel: Mapping[str, Mapping[date, float]],
    windows: tuple[int, ...] = (5, 20, 60, 120, 250),
    min_observations: int = 60,
    ewma_decay: float = 0.94,
) -> CorrelationReport:
    if not panel:
        raise ValueError("returns panel is empty")
    symbols = tuple(sorted(panel))
    if min_observations < 2:
        raise ValueError("min_observations must be >= 2")
    common_dates = sorted(
        set.intersection(*(set(panel[symbol]) for symbol in symbols))
    )
    if len(common_dates) < min_observations:
        raise ValueError(
            f"need {min_observations} common daily observations; got {len(common_dates)}"
        )
    values = {
        symbol: [panel[symbol][day] for day in common_dates]
        for symbol in symbols
    }
    pearson = {symbol: {} for symbol in symbols}
    spearman = {symbol: {} for symbol in symbols}
    cov = {symbol: {} for symbol in symbols}
    ewma = {symbol: {} for symbol in symbols}
    for left in symbols:
        for right in symbols:
            if left == right:
                pearson[left][right] = 1.0
                spearman[left][right] = 1.0
            else:
                pearson[left][right] = correlation(values[left], values[right])
                spearman[left][right] = correlation(
                    values[left], values[right], "spearman"
                )
            cov[left][right] = covariance(values[left], values[right])
            ewma[left][right] = ewma_covariance(
                values[left], values[right], ewma_decay
            )

    rolling: dict[int, dict[str, dict[str, float]]] = {}
    for window in windows:
        if window < 2:
            raise ValueError("rolling windows must be >= 2")
        if len(common_dates) < window:
            continue
        rolling[window] = {symbol: {} for symbol in symbols}
        for left in symbols:
            for right in symbols:
                rolling[window][left][right] = (
                    1.0
                    if left == right
                    else correlation(values[left][-window:], values[right][-window:])
                )
    return CorrelationReport(
        symbols=symbols,
        observation_dates=tuple(common_dates),
        pearson=pearson,
        spearman=spearman,
        covariance_daily=cov,
        rolling_pearson=rolling,
        ewma_covariance_daily=ewma,
    )
