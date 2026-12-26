"""Event-driven backtest: signal on a closed bar, fill at the next open, ATR trailing stop."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import sqrt
from statistics import fmean, stdev
from typing import Any

from pydantic import Field

from .bars import Bar
from .contracts import Contract, RiskRequest, Side
from .costs import CostSchedule
from .indicators import atr
from .risk import evaluate_risk
from .strategies import Strategy


class BacktestConfig(Contract):
    capital: float = Field(gt=0)
    costs: CostSchedule
    lot_size: float = Field(default=1.0, gt=0)
    trail_atr: float = Field(default=2.0, gt=0)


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
    initial_capital: float | None = None

    def summary(self) -> dict[str, float | int | None]:
        pnl = [t.net_pnl for t in self.trades]
        r = [t.r_multiple for t in self.trades]
        equity = peak = self.initial_capital or 0.0
        drawdown = 0.0
        for p in pnl:
            equity += p
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        losses = -sum(p for p in pnl if p < 0)
        return {
            "trades": len(pnl),
            "skipped_by_risk": self.skipped_by_risk,
            "net_pnl": sum(pnl),
            "ending_equity": equity if self.initial_capital is not None else None,
            "max_equity": peak if self.initial_capital is not None else None,
            "max_closed_drawdown_fraction": (
                drawdown / peak if self.initial_capital is not None and peak > 0 else None
            ),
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
    if any(b.time <= a.time for a, b in zip(bars, bars[1:], strict=False)):
        raise ValueError("backtest bars must be strictly increasing in time")
    costs, result = config.costs, Result([], initial_capital=config.capital)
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
) -> tuple[Result, list[dict[str, Any]]]:
    """Choose parameters on each training window, then score them on the unseen window."""
    if not grid or train <= 0 or test <= 0:
        raise ValueError("grid, train and test are required")
    combined, folds = Result([], initial_capital=config.capital), []
    begin = train
    while begin + 1 < len(bars):
        end = min(begin + test, len(bars))
        scored = []
        for params in grid:
            s = run_backtest(bars[begin - train : begin], factory(**params), config).summary()
            if s["trades"] >= min_trades:
                scored.append((s["expectancy_r"], params))
        fold: dict[str, Any] = {
            "train_start": bars[begin - train].time,
            "train_end": bars[begin - 1].time,
            "test_start": bars[begin].time,
            "test_end": bars[end - 1].time,
            "params": None,
            "train_trades": 0,
            "trades": 0,
        }
        if scored:
            best, params = max(scored, key=lambda x: x[0])
            strategy = factory(**params)
            first = max(0, begin - strategy.lookback)
            out = run_backtest(bars[first:end], strategy, config, start=begin - first)
            combined.trades += out.trades
            combined.skipped_by_risk += out.skipped_by_risk
            train_summary = s if params == scored[0][1] else run_backtest(
                bars[begin - train : begin], strategy, config
            ).summary()
            test_summary = out.summary()
            fold |= {
                "params": params,
                "train_r": best,
                "train_trades": train_summary["trades"],
                "trades": len(out.trades),
                "test_r": test_summary["expectancy_r"],
                "test_win_rate": test_summary["win_rate"],
                "test_profit_factor": test_summary["profit_factor"],
                "test_max_closed_drawdown_fraction": test_summary[
                    "max_closed_drawdown_fraction"
                ],
            }
        folds.append(fold)
        begin = end
    return combined, folds
