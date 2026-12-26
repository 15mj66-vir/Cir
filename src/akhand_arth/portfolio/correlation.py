"""Daily cross-asset correlation, covariance and rolling relationship diagnostics."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import sqrt
from statistics import mean
from typing import Mapping, Sequence


def _pearson(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("correlation requires paired observations")
    mx, my = mean(x), mean(y)
    dx, dy = [v - mx for v in x], [v - my for v in y]
    sx = sum(v * v for v in dx)
    sy = sum(v * v for v in dy)
    if sx <= 0 or sy <= 0:
        raise ValueError("correlation is undefined for a constant series")
    return sum(a * b for a, b in zip(dx, dy)) / sqrt(sx * sy)


def _ranks(values: Sequence[float]) -> list[float]:
    ordered = sorted(enumerate(values), key=lambda item: item[1])
    result = [0.0] * len(values)
    i = 0
    while i < len(ordered):
        j = i + 1
        while j < len(ordered) and ordered[j][1] == ordered[i][1]:
            j += 1
        rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            result[ordered[k][0]] = rank
        i = j
    return result


def correlation(x: Sequence[float], y: Sequence[float], method: str = "pearson") -> float:
    if method == "pearson":
        return _pearson(x, y)
    if method == "spearman":
        return _pearson(_ranks(x), _ranks(y))
    raise ValueError("method must be pearson or spearman")


def covariance(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("covariance requires paired observations")
    mx, my = mean(x), mean(y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (len(x) - 1)


def ewma_covariance(x: Sequence[float], y: Sequence[float], decay: float = 0.94) -> float:
    """Exponentially weighted covariance, with larger weights on recent observations."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("EWMA covariance requires paired observations")
    if not 0 < decay < 1:
        raise ValueError("decay must be between 0 and 1")
    weights = [decay ** (len(x) - 1 - i) for i in range(len(x))]
    total = sum(weights)
    mx = sum(w * v for w, v in zip(weights, x)) / total
    my = sum(w * v for w, v in zip(weights, y)) / total
    return sum(w * (a - mx) * (b - my) for w, a, b in zip(weights, x, y)) / total


@dataclass(frozen=True)
class CorrelationReport:
    symbols: tuple[str, ...]
    observation_dates: tuple[date, ...]
    pearson: dict[str, dict[str, float]]
    spearman: dict[str, dict[str, float]]
    covariance_daily: dict[str, dict[str, float]]
    rolling_pearson: dict[int, dict[str, dict[str, float]]]
    ewma_covariance_daily: dict[str, dict[str, float]]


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
    common = sorted(set.intersection(*(set(panel[s]) for s in symbols)))
    if len(common) < min_observations:
        raise ValueError(f"need {min_observations} common daily observations; got {len(common)}")
    values = {s: [panel[s][d] for d in common] for s in symbols}

    def matrix(fn):
        result: dict[str, dict[str, float]] = {}
        for left in symbols:
            result[left] = {}
            for right in symbols:
                result[left][right] = 1.0 if left == right and fn is correlation else fn(
                    values[left], values[right]
                )
        return result

    pearson = {s: {} for s in symbols}
    spearman = {s: {} for s in symbols}
    cov = {s: {} for s in symbols}
    ewma = {s: {} for s in symbols}
    for left in symbols:
        for right in symbols:
            pearson[left][right] = 1.0 if left == right else correlation(values[left], values[right])
            spearman[left][right] = 1.0 if left == right else correlation(values[left], values[right], "spearman")
            cov[left][right] = covariance(values[left], values[right])
            ewma[left][right] = ewma_covariance(values[left], values[right], ewma_decay)

    rolling: dict[int, dict[str, dict[str, float]]] = {}
    for window in windows:
        if window < 2:
            raise ValueError("rolling windows must be >= 2")
        if len(common) < window:
            continue
        rolling[window] = {s: {} for s in symbols}
        for left in symbols:
            for right in symbols:
                rolling[window][left][right] = 1.0 if left == right else correlation(
                    values[left][-window:], values[right][-window:]
                )
    return CorrelationReport(
        symbols, tuple(common), pearson, spearman, cov, rolling, ewma
    )
