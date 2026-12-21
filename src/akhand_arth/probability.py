"""Probability Intelligence: how sure are we, and how bad can it get?

Pure statistics on numbers the caller supplies. Nothing here predicts a price. Random
procedures take a seed, so the same input always gives the same answer.
"""
from __future__ import annotations

import random
from collections.abc import Sequence
from math import ceil, exp, inf, lgamma, log, sqrt
from statistics import NormalDist, fmean, stdev

_NORMAL = NormalDist()


def _finite(values: Sequence[float], least: int, name: str) -> list[float]:
    out = [float(v) for v in values]
    if len(out) < least:
        raise ValueError(f"{name} needs at least {least} values")
    if any(v != v or v in (inf, -inf) for v in out):
        raise ValueError(f"{name} must be finite")
    return out


def _counts(hits: int, total: int) -> None:
    if total < 1 or not 0 <= hits <= total:
        raise ValueError("need 0 <= hits <= total and total >= 1")


def win_rate_interval(wins: int, trades: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson interval: the range of true win rates that fits the observed one."""
    _counts(wins, trades)
    z = _NORMAL.inv_cdf(0.5 + confidence / 2)
    p, z2 = wins / trades, z * z
    centre = (p + z2 / (2 * trades)) / (1 + z2 / trades)
    half = z * sqrt(p * (1 - p) / trades + z2 / (4 * trades * trades)) / (1 + z2 / trades)
    return max(0.0, centre - half), min(1.0, centre + half)


def probability_win_rate_above(wins: int, trades: int, threshold: float) -> float:
    """Bayesian: P(true win rate > threshold), starting from a flat prior."""
    _counts(wins, trades)
    if not 0 < threshold < 1:
        raise ValueError("threshold must be between 0 and 1")
    a, b = wins + 1, trades - wins + 1
    # A Beta(a, b) tail with whole-number a and b is exactly a binomial sum.
    n = a + b - 1
    terms = (
        lgamma(n + 1) - lgamma(j + 1) - lgamma(n - j + 1)
        + j * log(threshold) + (n - j) * log(1 - threshold)
        for j in range(a)
    )
    return min(1.0, sum(exp(t) for t in terms))


def breakeven_win_rate(average_win: float, average_loss: float) -> float:
    """Both as positive sizes. Below this win rate the strategy loses money."""
    if average_win <= 0 or average_loss <= 0:
        raise ValueError("average win and loss must be positive sizes")
    return average_loss / (average_win + average_loss)


def mean_interval(
    values: Sequence[float], confidence: float = 0.95, draws: int = 2000, seed: int = 7
) -> tuple[float, float]:
    """Bootstrap interval for the average result. If it contains 0, the edge is unproven."""
    data = _finite(values, 2, "values")
    rng = random.Random(seed)
    means = sorted(fmean(rng.choices(data, k=len(data))) for _ in range(draws))
    tail = (1 - confidence) / 2
    return means[int(tail * draws)], means[min(draws - 1, ceil((1 - tail) * draws) - 1)]


def edge_p_value(values: Sequence[float]) -> float:
    """One-sided: chance of an average this good if there were no edge (large-sample)."""
    data = _finite(values, 2, "values")
    spread = stdev(data)
    if spread == 0:
        return 0.0 if data[0] > 0 else 1.0
    return 1 - _NORMAL.cdf(fmean(data) / (spread / sqrt(len(data))))


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Correct for having tried many strategies: the best of 20 looks good by luck alone."""
    if any(not 0 <= p <= 1 for p in p_values):
        raise ValueError("p-values must be between 0 and 1")
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    out, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        out[i] = running
    return out


def conditional_probability(
    event: Sequence[bool], condition: Sequence[bool]
) -> dict[str, float | int | tuple[float, float] | None]:
    """How often the event happened when the condition was true, against how often overall."""
    if len(event) != len(condition) or not event:
        raise ValueError("event and condition must have the same, non-zero length")
    given = [e for e, c in zip(event, condition, strict=True) if c]
    base = sum(event) / len(event)
    if not given:
        return {"samples": 0, "probability": None, "base_rate": base, "interval": None}
    return {
        "samples": len(given),
        "probability": sum(given) / len(given),
        "base_rate": base,
        "interval": win_rate_interval(sum(given), len(given)),
    }


def finish_above_probability(
    spot: float, level: float, years: float, vol: float, drift: float = 0.0
) -> float:
    """Lognormal model: P(price at the end is above level). Real tails are fatter."""
    if min(spot, level, years, vol) <= 0:
        raise ValueError("spot, level, years and vol must be positive")
    s = vol * sqrt(years)
    return _NORMAL.cdf((log(spot / level) + (drift - vol * vol / 2) * years) / s)


def touch_probability(
    spot: float, level: float, years: float, vol: float, drift: float = 0.0
) -> float:
    """Lognormal model: P(price trades at level at any time before the end)."""
    if min(spot, level, years, vol) <= 0:
        raise ValueError("spot, level, years and vol must be positive")
    if level == spot:
        return 1.0
    sign = 1 if level > spot else -1
    b, nu, s = abs(log(level / spot)), sign * (drift - vol * vol / 2), vol * sqrt(years)
    direct = _NORMAL.cdf((-b + nu * years) / s)
    reflected = exp(2 * nu * b / (vol * vol)) * _NORMAL.cdf((-b - nu * years) / s)
    return min(1.0, direct + reflected)


def brier_score(forecasts: Sequence[float], outcomes: Sequence[bool]) -> dict[str, float]:
    """Are the stated probabilities honest? skill > 0 means better than quoting the base rate."""
    if len(forecasts) != len(outcomes) or not forecasts:
        raise ValueError("forecasts and outcomes must have the same, non-zero length")
    if any(not 0 <= p <= 1 for p in forecasts):
        raise ValueError("forecasts must be between 0 and 1")
    score = fmean((p - o) ** 2 for p, o in zip(forecasts, outcomes, strict=True))
    base = fmean(outcomes)
    reference = base * (1 - base)
    return {
        "brier": score,
        "reference": reference,
        "skill": 1 - score / reference if reference else 0.0,
    }


def tail_loss(values: Sequence[float], confidence: float = 0.95) -> tuple[float, float]:
    """(value at risk, expected shortfall) as positive losses, from history."""
    data = sorted(_finite(values, 20, "values"))
    if not 0.5 < confidence < 1:
        raise ValueError("confidence must be between 0.5 and 1")
    # The small subtraction stops 100 * (1 - 0.95) = 5.000000000000004 rounding up to 6.
    k = max(1, ceil(len(data) * (1 - confidence) - 1e-9))
    return max(0.0, -data[k - 1]), max(0.0, -fmean(data[:k]))


def drawdown_risk(
    results_r: Sequence[float],
    limit_r: float,
    trades: int = 100,
    paths: int = 1000,
    seed: int = 7,
) -> dict[str, float]:
    """Reshuffle past results into many futures: how often does the fall reach limit_r?"""
    data = _finite(results_r, 10, "results")
    if limit_r <= 0 or trades < 1 or paths < 1:
        raise ValueError("limit_r, trades and paths must be positive")
    rng, worst = random.Random(seed), []
    for _ in range(paths):
        equity = peak = fall = 0.0
        for r in rng.choices(data, k=trades):
            equity += r
            peak = max(peak, equity)
            fall = max(fall, peak - equity)
        worst.append(fall)
    worst.sort()
    return {
        "probability": sum(f >= limit_r for f in worst) / paths,
        "median_drawdown_r": worst[paths // 2],
        "p95_drawdown_r": worst[min(paths - 1, int(0.95 * paths))],
    }
