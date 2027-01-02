"""Event-driven backtest: signal on a closed bar, fill at the next open, ATR trailing stop."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import sqrt
from statistics import fmean, stdev
from typing import Any

from .bars import Bar
from .contracts import Contract, RiskRequest, Side
from .costs import CostSchedule
from .indicators import atr
from .risk import evaluate_risk
from .strategies import Strategy


class BacktestConfig(Contract):
    capital: float
    costs: CostSchedule
    lot_size: float = 1.0
    trail_atr: float = 2.0


class ClosedTrade(Contract):
    side: Side
    entry_time: datetime
    exit_time: datetime
    entry: float
    exit: float
    units: float
    net_pnl: float
    planned_loss: float
    reason: str

    @property
    def r_multiple(self) -> float:
        return self.net_pnl / self.planned_loss


@dataclass
class Result:
    trades: list[ClosedTrade]
    skipped_by_risk: int = 0

    def summary(self) -> dict[str, float | int | None]:
        pnl = [t.net_pnl for t in self.trades]
        r = [t.r_multiple for t in self.trades]
        equity = peak = drawdown = 0.0
        for p in pnl:
            equity += p
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        losses = -sum(p for p in pnl if p < 0)
        return {
            "trades": len(pnl),
            "skipped_by_risk": self.skipped_by_risk,
            "net_pnl": sum(pnl),
            "win_rate": sum(p > 0 for p in pnl) / len(pnl) if pnl else None,
            "expectancy_r": fmean(r) if r else None,
            # |t| below about 2 means the result is indistinguishable from luck.
            "t_stat": fmean(r) / (stdev(r) / sqrt(len(r))) if len(r) > 1 and stdev(r) else None,
            "profit_factor": sum(p for p in pnl if p > 0) / losses if losses else None,
            "max_closed_drawdown": drawdown,
            "worst_r": min(r) if r else None,
        }


def run_backtest(
    bars: Sequence[Bar], strategy: Strategy, config: BacktestConfig, start: int = 0
) -> Result:
    """`start` is the first bar whose close may give a signal; earlier bars are warm-up."""
    costs, result = config.costs, Result([])
    i = max(strategy.lookback - 1, start)
    while i < len(bars) - 1:
        signal = strategy.rule(bars[i + 1 - strategy.lookback : i + 1])
        if signal is None:
            i += 1
            continue
        sign = 1 if signal.side is Side.BUY else -1
        raw = bars[i + 1].open
        stop = raw - sign * signal.stop_distance
        if stop <= 0:
            i += 1
            continue
        decision = evaluate_risk(
            RiskRequest(
                capital=config.capital,
                entry_price=raw,
                stop_price=stop,
                side=signal.side,
                quantity_multiplier=config.lot_size,
                estimated_round_trip_cost=costs.fixed_round_trip,
                estimated_cost_per_unit=costs.planned_per_unit(raw, stop),
            )
        )
        if not decision.allowed:
            result.skipped_by_risk += 1
            i += 1
            continue

        j, exit_raw, why = i + 1, 0.0, ""
        while True:
            bar = bars[j]
            if sign * (bar.open - stop) <= 0:
                exit_raw, why = bar.open, "gap through stop"
            elif (bar.low <= stop) if sign > 0 else (bar.high >= stop):
                exit_raw, why = stop, "stop"
            elif j == len(bars) - 1:
                exit_raw, why = bar.close, "end of data"
            if why:
                break
            # The new stop uses this closed bar, so it applies from the next bar only.
            trail = bar.close - sign * config.trail_atr * atr(bars[j - 14 : j + 1])
            stop = max(stop, trail) if sign > 0 else min(stop, trail)
            j += 1

        entry = raw * (1 + sign * costs.slippage_rate)
        exit_ = exit_raw * (1 - sign * costs.slippage_rate)
        buy, sell = (entry, exit_) if sign > 0 else (exit_, entry)
        units = decision.units
        net = (sell - buy - costs.fees_per_unit(buy, sell)) * units - costs.fixed_round_trip
        result.trades.append(
            ClosedTrade(
                side=signal.side,
                entry_time=bars[i + 1].time,
                exit_time=bars[j].time,
                entry=entry,
                exit=exit_,
                units=units,
                net_pnl=net,
                planned_loss=decision.estimated_loss,
                reason=why,
            )
        )
        i = j
    return result


def walk_forward(
    bars: Sequence[Bar],
    factory: Callable[..., Strategy],
    grid: Sequence[dict[str, Any]],
    config: BacktestConfig,
    train: int,
    test: int,
    min_trades: int = 10,
    embargo: int = 0,
    label_horizon: int = 0,
) -> tuple[Result, list[dict[str, Any]]]:
    """Choose parameters on each training window, then score them on the unseen window."""
    if not isinstance(train, int) or isinstance(train, bool) or train <= 0:
        raise ValueError("train must be a positive integer")
    if not isinstance(test, int) or isinstance(test, bool) or test <= 0:
        raise ValueError("test must be a positive integer")
    if not isinstance(min_trades, int) or isinstance(min_trades, bool) or min_trades <= 0:
        raise ValueError("min_trades must be a positive integer")
    if not isinstance(embargo, int) or isinstance(embargo, bool) or embargo < 0:
        raise ValueError("embargo must be a non-negative integer")
    if not isinstance(label_horizon, int) or isinstance(label_horizon, bool) or label_horizon < 0:
        raise ValueError("label_horizon must be a non-negative integer")
    if not isinstance(grid, Sequence) or isinstance(grid, (str, bytes)) or not grid:
        raise ValueError("grid must be a non-empty sequence of parameter mappings")
    if any(not isinstance(params, dict) for params in grid):
        raise ValueError("each grid entry must be a parameter mapping")
    if any(not isinstance(key, str) or not key for params in grid for key in params):
        raise ValueError("parameter names must be non-empty strings")
    try:
        if any(left.time >= right.time for left, right in zip(bars, bars[1:], strict=False)):
            raise ValueError("bars must be strictly chronological with unique timestamps")
    except TypeError:
        raise ValueError("bars must have mutually comparable timestamps") from None
    begin = train + embargo + label_horizon
    if len(bars) < begin + test:
        raise ValueError("bars must contain at least one complete training and test window")
    combined, folds = Result([]), []
    while begin + 1 < len(bars):
        end = min(begin + test, len(bars))
        train_end = begin - embargo - label_horizon
        train_start = train_end - train
        scored = []
        for params in grid:
            s = run_backtest(bars[train_start:train_end], factory(**params), config).summary()
            if s["trades"] >= min_trades:
                scored.append((s["expectancy_r"], params))
        fold: dict[str, Any] = {
            "train_start": bars[train_start].time,
            "train_end": bars[train_end - 1].time,
            "embargo_bars": embargo,
            "purged_label_bars": label_horizon,
            "test_start": bars[begin].time,
            "test_end": bars[end - 1].time,
            "test_bars": end - begin,
            "test_window_complete": end - begin == test,
            "params": None,
            "trades": 0,
        }
        if scored:
            best, params = max(scored, key=lambda x: x[0])
            strategy = factory(**params)
            first = max(0, begin - strategy.lookback)
            out = run_backtest(bars[first:end], strategy, config, start=begin - first)
            combined.trades += out.trades
            combined.skipped_by_risk += out.skipped_by_risk
            fold |= {"params": params, "train_r": best, "trades": len(out.trades)}
            fold["test_r"] = out.summary()["expectancy_r"]
        folds.append(fold)
        begin = end
    return combined, folds
