"""Market Cycle Intelligence: is there really a cycle, or does it only look like one?

Every candidate cycle must beat a statistical test, corrected for how many were tried.
Gann, Elliott and similar ideas are not used: they give no testable rule here.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from math import comb, cos, exp, log, pi, sin, sqrt
from statistics import NormalDist, fmean

from .contracts import Contract
from .probability import holm_adjust

_NORMAL = NormalDist()
MAX_RETURNS = 512  # keeps the spectrum fast; the most recent returns are used


class CycleReport(Contract):
    observations: int
    dominant_period_bars: float | None
    dominant_period_p: float | None
    hurst: float | None
    persistence: str  # trending, mean_reverting or random
    persistence_p: float | None
    calendar_effects: list[str]
    proven: bool
    limitations: list[str]


def _log_returns(closes: Sequence[float]) -> list[float]:
    if any(not 0 < c < float("inf") for c in closes):
        raise ValueError("closes must be positive and finite")
    return [log(b / a) for a, b in zip(closes, closes[1:], strict=False)]


def _normal_scores(values: Sequence[float]) -> list[float]:
    """Replace values with bell-curve scores by rank, so a few crash days cannot fake a cycle."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    for rank, i in enumerate(order):
        out[i] = _NORMAL.inv_cdf((rank + 0.5) / len(values))
    return out


def dominant_cycle(returns: Sequence[float]) -> tuple[float, float]:
    """(period in bars, p-value) of the strongest rhythm, by Fisher's exact g test."""
    data = list(returns)[-MAX_RETURNS:]
    n = len(data)
    if n < 32:
        raise ValueError("at least 32 returns are needed")
    x = _normal_scores(data)
    m = (n - 1) // 2
    power = []
    for k in range(1, m + 1):
        w = 2 * pi * k / n
        a = sum(v * cos(w * t) for t, v in enumerate(x))
        b = sum(v * sin(w * t) for t, v in enumerate(x))
        power.append(a * a + b * b)
    top = max(range(m), key=power.__getitem__)
    g = power[top] / sum(power)
    # The exact alternating series loses precision when g is small, where p is about 1.
    if m * (1 - g) ** (m - 1) > 1:
        return n / (top + 1), 1.0
    p = sum(
        (-1) ** (j - 1) * exp(log(comb(m, j)) + (m - 1) * log(1 - j * g))
        for j in range(1, int(1 / g) + 1)
        if j * g < 1
    )
    return n / (top + 1), min(1.0, max(0.0, p))


def variance_ratio(returns: Sequence[float], q: int) -> tuple[float, float]:
    """(ratio, two-sided p). Above 1 trends, below 1 reverts. Lo-MacKinlay, robust to
    changing volatility."""
    n = len(returns)
    if q < 2 or n < 4 * q:
        raise ValueError("need q >= 2 and at least 4q returns")
    mu = fmean(returns)
    d = [r - mu for r in returns]
    total = sum(v * v for v in d)
    if total == 0:
        raise ValueError("returns do not vary")
    ratio, variance = 1.0, 0.0
    for lag in range(1, q):
        weight = 2 * (1 - lag / q)
        ratio += weight * sum(d[t] * d[t - lag] for t in range(lag, n)) / total
        delta = sum((d[t] * d[t - lag]) ** 2 for t in range(lag, n)) / total**2
        variance += weight**2 * delta
    z = (ratio - 1) / sqrt(variance) if variance else 0.0
    return ratio, 2 * (1 - _NORMAL.cdf(abs(z)))


def calendar_effects(
    days: Sequence[date], returns: Sequence[float], alpha: float = 0.05
) -> list[str]:
    """Weekday and month effects that survive correction for all of them being tested."""
    names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    groups: dict[str, list[float]] = {}
    for day, r in zip(days, returns, strict=True):
        groups.setdefault(names[day.weekday()], []).append(r)
        groups.setdefault(day.strftime("month %m"), []).append(r)
    tested, p_values = [], []
    for name, rs in sorted(groups.items()):
        rest = [r for r in returns] if len(rs) >= 30 else []
        others = len(rest) - len(rs)
        if others < 30:
            continue
        gap = fmean(rs) - (sum(rest) - sum(rs)) / others
        mean = fmean(rest)
        spread = sqrt(fmean((r - mean) ** 2 for r in rest) * (1 / len(rs) + 1 / others))
        if spread == 0:
            continue
        tested.append((name, gap))
        p_values.append(2 * (1 - _NORMAL.cdf(abs(gap) / spread)))
    return [
        f"{name}: {gap * 100:+.3f}% against other days (p={p:.3f})"
        for (name, gap), p in zip(tested, holm_adjust(p_values), strict=True)
        if p < alpha
    ]


def assess_cycles(
    closes: Sequence[float], days: Sequence[date] | None = None, alpha: float = 0.05
) -> CycleReport:
    """Set `days` only for daily bars; calendar effects mean nothing inside one day."""
    if days is not None and len(days) != len(closes):
        raise ValueError("days and closes must have the same length")
    returns = _log_returns(closes)
    limits = ["A past cycle can stop at any time; this is context, not a signal."]
    if len(returns) < 100 or max(returns) == min(returns):
        return CycleReport(
            observations=len(returns), dominant_period_bars=None, dominant_period_p=None,
            hurst=None, persistence="random", persistence_p=None, calendar_effects=[],
            proven=False, limitations=["At least 100 varying returns are needed.", *limits],
        )
    period, period_p = dominant_cycle(returns)
    spans = [q for q in (2, 4, 8, 16) if len(returns) >= 4 * q]
    ratios = [variance_ratio(returns, q) for q in spans]
    adjusted = holm_adjust([p for _, p in ratios])
    # Hurst from how variance grows with the holding period: 0.5 is a pure random walk.
    points = [(0.0, 0.0)] + [
        (log(q), log(max(ratio, 1e-9))) for q, (ratio, _) in zip(spans, ratios, strict=True)
    ]
    mx, my = fmean(x for x, _ in points), fmean(y for _, y in points)
    slope = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _ in points)
    best = min(range(len(spans)), key=adjusted.__getitem__)
    significant = adjusted[best] < alpha
    calendar = calendar_effects(days[1:], returns, alpha) if days is not None else []
    return CycleReport(
        observations=len(returns),
        dominant_period_bars=round(period, 2),
        dominant_period_p=period_p,
        hurst=0.5 + slope / 2,
        persistence=(
            "random" if not significant else "trending" if ratios[best][0] > 1 else "mean_reverting"
        ),
        persistence_p=adjusted[best],
        calendar_effects=calendar,
        proven=period_p < alpha or significant or bool(calendar),
        limitations=limits,
    )
