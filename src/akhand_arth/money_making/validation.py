"""Validation metrics: trade statistics, equity statistics, Monte Carlo and random-entry checks."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from math import sqrt
from random import Random
from statistics import fmean, pstdev

from ..costs import CostSchedule
from .engine import Trade, walk_trade
from .features import Series
from .library import StrategyDef


def _max_dd(values: Sequence[float]) -> float:
    equity = peak = dd = 0.0
    for v in values:
        equity += v
        peak = max(peak, equity)
        dd = max(dd, peak - equity)
    return dd


def trade_metrics(trades: Sequence[Trade]) -> dict:
    """R-based statistics. 1R = the planned loss of that trade (about Rs 10,000)."""
    rs = [t.r for t in sorted(trades, key=lambda t: t.exit_date)]
    n = len(rs)
    if n == 0:
        return {"trades": 0}
    wins, losses = [r for r in rs if r > 0], [r for r in rs if r <= 0]
    gross_loss = -sum(losses)
    sd = pstdev(rs) if n > 1 else 0.0
    by_year: dict[int, float] = defaultdict(float)
    by_month: dict[tuple[int, int], float] = defaultdict(float)
    for t in trades:
        by_year[t.exit_date.year] += t.r
        by_month[(t.exit_date.year, t.exit_date.month)] += t.r
    months = list(by_month.values())
    downside = [m for m in months if m < 0]
    dd = _max_dd(rs)
    mean_m = fmean(months)
    sd_m = pstdev(months) if len(months) > 1 else 0.0
    dsd = sqrt(sum(m * m for m in downside) / len(months)) if downside else 0.0
    return {
        "trades": n,
        "win_rate": len(wins) / n,
        "profit_factor": sum(wins) / gross_loss if gross_loss else None,
        "expectancy_r": fmean(rs),
        "t_stat": fmean(rs) / (sd / sqrt(n)) if sd else None,
        "avg_win_r": fmean(wins) if wins else 0.0,
        "avg_loss_r": fmean(losses) if losses else 0.0,
        "payoff_ratio": (fmean(wins) / -fmean(losses))
        if wins and losses and fmean(losses)
        else None,
        "total_r": sum(rs),
        "net_pnl": sum(t.net_pnl for t in trades),
        "max_drawdown_r": dd,
        "recovery_factor": sum(rs) / dd if dd else None,
        "sharpe_monthly": mean_m / sd_m * sqrt(12) if sd_m else None,
        "sortino_monthly": mean_m / dsd * sqrt(12) if dsd else None,
        "years_positive": sum(v > 0 for v in by_year.values()) / len(by_year),
        "by_year_r": {str(k): round(v, 2) for k, v in sorted(by_year.items())},
        "avg_hold_days": fmean((t.exit_date - t.entry_date).days for t in trades),
    }


def equity_metrics(curve: Sequence[tuple[date, float]], capital: float) -> dict:
    if len(curve) < 2:
        return {}
    vals = [v for _, v in curve]
    rets = [b / a - 1 for a, b in zip(vals, vals[1:], strict=False) if a]
    peak, dd, dd_start, worst = vals[0], 0.0, curve[0][0], (None, None)
    for d, v in curve:
        if v > peak:
            peak, dd_start = v, d
        if (peak - v) / peak > dd:
            dd, worst = (peak - v) / peak, (dd_start, d)
    years = (curve[-1][0] - curve[0][0]).days / 365.25
    mean, sd = fmean(rets), pstdev(rets)
    down = [r for r in rets if r < 0]
    dsd = sqrt(sum(r * r for r in down) / len(rets)) if down else 0.0
    cagr = (vals[-1] / capital) ** (1 / years) - 1 if years > 0 and vals[-1] > 0 else None
    by_year: dict[int, list[float]] = defaultdict(list)
    for d, v in curve:
        by_year[d.year].append(v)
    yearly, prev = {}, capital
    for y in sorted(by_year):
        yearly[str(y)] = round(by_year[y][-1] / prev - 1, 4)
        prev = by_year[y][-1]
    return {
        "start": str(curve[0][0]),
        "end": str(curve[-1][0]),
        "final_equity": vals[-1],
        "total_return": vals[-1] / capital - 1,
        "cagr": cagr,
        "max_drawdown_pct": dd,
        "max_drawdown_window": [str(worst[0]), str(worst[1])],
        "sharpe": mean / sd * sqrt(252) if sd else None,
        "sortino": mean / dsd * sqrt(252) if dsd else None,
        "calmar": cagr / dd if cagr is not None and dd else None,
        "yearly_return": yearly,
    }


def monte_carlo(rs: Sequence[float], runs: int = 2000, seed: int = 7) -> dict:
    """Shuffle the order of trade results: how bad can the drawdown get by luck of sequence?"""
    if len(rs) < 2:
        return {}
    rng, dds = Random(seed), []
    pool = list(rs)
    for _ in range(runs):
        rng.shuffle(pool)
        dds.append(_max_dd(pool))
    dds.sort()
    return {
        "median_max_dd_r": dds[runs // 2],
        "p95_max_dd_r": dds[int(runs * 0.95)],
        "p99_max_dd_r": dds[int(runs * 0.99)],
    }


def random_benchmark(
    trades: Sequence[Trade],
    universe: dict[str, Series],
    st: StrategyDef,
    costs: CostSchedule,
    capital: float,
    runs: int = 20,
    seed: int = 11,
) -> dict:
    """Same symbols, years and exit rules, but random entry days. Does the entry rule add value?"""
    if not trades:
        return {}
    rng, actual, means = Random(seed), fmean(t.r for t in trades), []
    for _ in range(runs):
        rs = []
        for t in trades:
            s = universe[t.symbol]
            first = (k for k, d in enumerate(s.dates) if d.year == t.entry_date.year)
            lo = max(220, next(first, 220))
            hi = min(len(s) - 2, lo + 260)
            if hi <= lo:
                continue
            rt = walk_trade(s, rng.randint(lo, hi), st, costs, capital)
            if rt is not None:
                rs.append(rt.r)
        if rs:
            means.append(fmean(rs))
    if not means:
        return {}
    return {
        "random_mean_r": fmean(means),
        "beats_random_pct": 100 * sum(actual > m for m in means) / len(means),
    }


def by_regime(trades: Sequence[Trade], regime_of) -> dict[str, dict]:
    groups: dict[str, list[float]] = defaultdict(list)
    for t in trades:
        g = regime_of(t.entry_date)
        if g is not None:
            groups[str(g)].append(t.r)
    return {k: {"trades": len(v), "expectancy_r": fmean(v)} for k, v in sorted(groups.items())}
