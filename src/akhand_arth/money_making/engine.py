"""Trade simulation: signal on a closed bar, fill at the next open, ATR trailing stop.

Two modes:
- `standalone`: one strategy, every instrument, trades sized independently at 0.5% planned risk.
  This measures the edge of a rule.
- `portfolio`: many strategies sharing one Rs 20 lakh paper account under the Risk Guardian:
  0.5% planned risk per trade, daily loss limit, open-risk, position and notional caps.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date

from ..contracts import RiskRequest, Side
from ..costs import CostSchedule
from ..risk import evaluate_risk
from .features import Series
from .library import StrategyDef


@dataclass
class Trade:
    symbol: str
    strategy: str
    side: str
    entry_date: date
    exit_date: date
    entry: float
    exit: float
    units: float
    net_pnl: float
    planned_loss: float
    reason: str
    entry_index: int
    exit_index: int

    @property
    def r(self) -> float:
        return self.net_pnl / self.planned_loss if self.planned_loss else 0.0


def _size(capital: float, raw: float, stop: float, sign: int, costs: CostSchedule):
    return evaluate_risk(
        RiskRequest(
            capital=capital,
            entry_price=raw,
            stop_price=stop,
            side=Side.BUY if sign > 0 else Side.SELL,
            estimated_round_trip_cost=costs.fixed_round_trip,
            estimated_cost_per_unit=costs.planned_per_unit(raw, stop),
        )
    )


def _net(raw_in: float, raw_out: float, sign: int, units: float, costs: CostSchedule) -> tuple:
    entry = raw_in * (1 + sign * costs.slippage_rate)
    exit_ = raw_out * (1 - sign * costs.slippage_rate)
    buy, sell = (entry, exit_) if sign > 0 else (exit_, entry)
    net = (sell - buy - costs.fees_per_unit(buy, sell)) * units - costs.fixed_round_trip
    return entry, exit_, net


def _target(raw: float, stop: float, st: StrategyDef) -> float | None:
    return None if st.target_r is None else raw + st.target_r * (raw - stop)


def _target_fill(s: Series, j: int, entry_i: int, target: float | None, sign: int) -> float | None:
    """Fill at the target, or at the open if it gapped past. Callers check the stop first."""
    if target is None:
        return None
    if j > entry_i and sign * (s.open[j] - target) >= 0:
        return s.open[j]
    return target if sign * ((s.high[j] if sign > 0 else s.low[j]) - target) >= 0 else None


def walk_trade(
    s: Series,
    i: int,
    st: StrategyDef,
    costs: CostSchedule,
    capital: float,
    max_units: float | None = None,
) -> Trade | None:
    """Enter at the open after signal bar i and follow the exit rules to the end."""
    e, sign = i + 1, st.sign
    if e >= len(s):
        return None
    a = s.ind["atr"][i]
    if a != a or a <= 0:
        return None
    raw = s.open[e]
    stop = raw - sign * st.stop_atr * a
    if stop <= 0:
        return None
    decision = _size(capital, raw, stop, sign, costs)
    if not decision.allowed:
        return None
    units, planned = decision.units, decision.estimated_loss
    if max_units is not None and units > max_units:
        planned *= max_units / units
        units = float(int(max_units))
        if units < 1:
            return None
    target = _target(raw, stop, st)
    j, last = e, len(s) - 1
    while True:
        if j > e and sign * (s.open[j] - stop) <= 0:
            out, why = s.open[j], "gap through stop"
            break
        if (s.low[j] <= stop) if sign > 0 else (s.high[j] >= stop):
            out, why = stop, "stop"
            break
        hit = _target_fill(s, j, e, target, sign)
        if hit is not None:
            out, why = hit, "target"
            break
        if st.exit_rule is not None and st.exit_rule(s, j):
            out, why = s.close[j], "exit rule"
            break
        if j - e + 1 >= st.max_hold:
            out, why = s.close[j], "time"
            break
        if j == last:
            out, why = s.close[j], "end of data"
            break
        trail = s.close[j] - sign * st.trail_atr * s.ind["atr"][j]
        stop = max(stop, trail) if sign > 0 else min(stop, trail)
        j += 1
    entry, exit_, net = _net(raw, out, sign, units, costs)
    return Trade(
        s.symbol,
        st.name,
        st.side,
        s.dates[e],
        s.dates[j],
        entry,
        exit_,
        units,
        net,
        planned,
        why,
        e,
        j,
    )


def signals(s: Series, st: StrategyDef) -> list[bool]:
    if "delivery" in st.needs and not any(x is not None for x in s.delivery):
        return [False] * len(s)
    out = [False] * len(s)
    for i in range(1, len(s) - 1):
        try:
            out[i] = bool(st.rule(s, i))
        except (IndexError, ZeroDivisionError):
            out[i] = False
    return out


def standalone(
    universe: Sequence[Series],
    st: StrategyDef,
    costs: CostSchedule,
    capital: float,
    start: date,
    end: date,
    cache: dict | None = None,
) -> list[Trade]:
    trades: list[Trade] = []
    for s in universe:
        sig = cache[(s.symbol, st.name)] if cache is not None else signals(s, st)
        i = 0
        while i < len(s) - 1:
            if sig[i] and start <= s.dates[i] <= end:
                t = walk_trade(s, i, st, costs, capital)
                if t is not None:
                    trades.append(t)
                    i = t.exit_index
                    continue
            i += 1
    return trades


# ---- portfolio ---------------------------------------------------------------------------------


@dataclass
class GuardianLimits:
    capital: float = 2_000_000
    risk_fraction: float = 0.005  # 0.5% planned risk per trade (standing rule)
    daily_loss_fraction: float = 0.015  # 1.5%: no new entries that day (standing rule)
    max_positions: int = 10
    max_open_risk_fraction: float = 0.05
    max_position_notional_fraction: float = 0.20
    max_gross_notional_fraction: float = 2.0  # futures margin allows > 1x; shorts are futures


@dataclass
class _Pos:
    s: Series
    st: StrategyDef
    entry_i: int
    raw: float
    units: float
    stop: float
    planned: float
    target: float | None = None


@dataclass
class PortfolioResult:
    trades: list[Trade] = field(default_factory=list)
    equity: list[tuple[date, float]] = field(default_factory=list)
    blocked_days: int = 0
    skipped: dict[str, int] = field(default_factory=dict)


def portfolio(
    universe: Sequence[Series],
    strategies: Sequence[StrategyDef],
    costs: CostSchedule,
    limits: GuardianLimits,
    start: date,
    end: date,
    allow: Callable[[StrategyDef, date], bool],
    priority: dict[str, float],
    cache: dict,
) -> PortfolioResult:
    res = PortfolioResult()
    idx = {s.symbol: {d: k for k, d in enumerate(s.dates)} for s in universe}
    days = sorted({d for s in universe for d in s.dates if start <= d <= end})
    open_: dict[str, _Pos] = {}
    pending: list[tuple[float, StrategyDef, Series, int]] = []
    realized = 0.0
    cap = limits.capital

    def skip(reason: str) -> None:
        res.skipped[reason] = res.skipped.get(reason, 0) + 1

    def close(p: _Pos, j: int, price: float, why: str) -> float:
        entry, exit_, net = _net(p.raw, price, p.st.sign, p.units, costs)
        res.trades.append(
            Trade(
                p.s.symbol,
                p.st.name,
                p.st.side,
                p.s.dates[p.entry_i],
                p.s.dates[j],
                entry,
                exit_,
                p.units,
                net,
                p.planned,
                why,
                p.entry_i,
                j,
            )
        )
        return net

    for d in days:
        today = 0.0
        # 1. Gaps through stops at the open.
        for sym in list(open_):
            p = open_[sym]
            j = idx[sym].get(d)
            if j is not None and j > p.entry_i and p.st.sign * (p.s.open[j] - p.stop) <= 0:
                today += close(p, j, p.s.open[j], "gap through stop")
                del open_[sym]
        # 2. Daily loss check at the open (realised gaps plus the open's mark-to-market).
        mtm_open = today
        for sym, p in open_.items():
            j = idx[sym].get(d)
            if j is not None and j > 0:
                mtm_open += p.st.sign * (p.s.open[j] - p.s.close[j - 1]) * p.units
        blocked = mtm_open <= -limits.daily_loss_fraction * cap
        if blocked and pending:
            res.blocked_days += 1
        # 3. Entries from yesterday's signals, best score first.
        for _, st, s, i in sorted(pending, key=lambda x: (-x[0], x[1].name, x[2].symbol)):
            if blocked:
                skip("daily loss limit")
                continue
            if s.symbol in open_:
                skip("already holding")
                continue
            if len(open_) >= limits.max_positions:
                skip("max positions")
                continue
            e = i + 1
            if e >= len(s) or s.dates[e] != d:
                continue
            a = s.ind["atr"][i]
            raw, sign = s.open[e], st.sign
            stop = raw - sign * st.stop_atr * a
            if a != a or a <= 0 or stop <= 0:
                continue
            dec = evaluate_risk(
                RiskRequest(
                    capital=cap,
                    risk_fraction=limits.risk_fraction,
                    entry_price=raw,
                    stop_price=stop,
                    side=Side.BUY if sign > 0 else Side.SELL,
                    estimated_round_trip_cost=costs.fixed_round_trip,
                    estimated_cost_per_unit=costs.planned_per_unit(raw, stop),
                )
            )
            if not dec.allowed:
                skip("risk guardian deny")
                continue
            units, planned = dec.units, dec.estimated_loss
            max_units = int(limits.max_position_notional_fraction * cap / raw)
            if units > max_units:
                planned *= max_units / units
                units = float(max_units)
            if units < 1:
                skip("notional cap")
                continue
            gross = sum(q.raw * q.units for q in open_.values()) + raw * units
            if gross > limits.max_gross_notional_fraction * cap:
                skip("gross notional cap")
                continue
            if (
                sum(q.planned for q in open_.values()) + planned
                > limits.max_open_risk_fraction * cap
            ):
                skip("open risk cap")
                continue
            open_[s.symbol] = _Pos(
                s, st, e, raw, units, stop, planned, _target(raw, stop, st)
            )
        pending = []
        # 4. Intraday stops, close-based exits, then trail the stop for tomorrow.
        for sym in list(open_):
            p = open_[sym]
            j = idx[sym].get(d)
            if j is None:
                continue
            s, sign = p.s, p.st.sign
            why = price = None
            hit = _target_fill(s, j, p.entry_i, p.target, sign)
            if (s.low[j] <= p.stop) if sign > 0 else (s.high[j] >= p.stop):
                why, price = "stop", p.stop
            elif hit is not None:
                why, price = "target", hit
            elif p.st.exit_rule is not None and p.st.exit_rule(s, j):
                why, price = "exit rule", s.close[j]
            elif j - p.entry_i + 1 >= p.st.max_hold:
                why, price = "time", s.close[j]
            elif j == len(s) - 1 or d == days[-1]:
                why, price = "end of data", s.close[j]
            if why:
                today += close(p, j, price, why)
                del open_[sym]
                continue
            trail = s.close[j] - sign * p.st.trail_atr * s.ind["atr"][j]
            p.stop = max(p.stop, trail) if sign > 0 else min(p.stop, trail)
        realized += today
        # 5. Mark to market at the close.
        unreal = 0.0
        for sym, p in open_.items():
            j = idx[sym].get(d)
            j = j if j is not None else p.s.index_on_or_before(d)
            unreal += p.st.sign * (p.s.close[j] - p.raw) * p.units
        res.equity.append((d, cap + realized + unreal))
        # 6. Signals at today's close for tomorrow's open.
        for s in universe:
            j = idx[s.symbol].get(d)
            if j is None or j >= len(s) - 1:
                continue
            for st in strategies:
                if cache[(s.symbol, st.name)][j] and allow(st, d):
                    pending.append((priority.get(st.name, 0.0), st, s, j))
    for p in open_.values():  # instruments with no bar on the final day
        j = p.s.index_on_or_before(days[-1])
        realized += close(p, j, p.s.close[j], "end of data")
    if res.equity:
        res.equity[-1] = (res.equity[-1][0], cap + realized)
    return res
