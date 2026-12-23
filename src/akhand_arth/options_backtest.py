"""Intraday multi-leg options backtest on underlying bars.

Strike selection (ATM offset or nearest premium), per-leg stop loss, target,
trailing stop and re-entry, strategy-level stop/target, and a timed square-off.

Premiums come from a pricer. The default pricer is a Black-Scholes *model* at a
fixed volatility: its results show how the rules behave, they are not traded
option prices and never proof of future profit. Pass a pricer backed by real
option-chain history to test against recorded premiums.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from statistics import fmean
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from .bars import Bar
from .contracts import Contract, Side
from .options import OptionKind, black_scholes

IST = ZoneInfo("Asia/Kolkata")
TICK = 0.05
MARKET_CLOSE = time(15, 30)

Pricer = Callable[[OptionKind, float, float, datetime, date], float]


class StrikeRule(Contract):
    mode: Literal["atm_offset", "premium_near"] = "atm_offset"
    offset: int = Field(default=0, ge=-30, le=30, description="Strikes away from ATM; + is OTM")
    premium: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def premium_needed(self) -> StrikeRule:
        if self.mode == "premium_near" and self.premium is None:
            raise ValueError("premium_near needs a premium")
        return self


class LegConfig(Contract):
    kind: OptionKind
    side: Side
    lots: int = Field(default=1, ge=1, le=50)
    strike: StrikeRule = StrikeRule()
    stop_loss_pct: float | None = Field(default=None, gt=0, le=10)
    target_pct: float | None = Field(default=None, gt=0, le=1)
    trail_every_pct: float | None = Field(default=None, gt=0, le=1)
    trail_by_pct: float | None = Field(default=None, gt=0, le=1)
    re_entries: int = Field(default=0, ge=0, le=5)

    @model_validator(mode="after")
    def trail_pair(self) -> LegConfig:
        if (self.trail_every_pct is None) != (self.trail_by_pct is None):
            raise ValueError("trail_every_pct and trail_by_pct go together")
        if self.trail_every_pct is not None and self.stop_loss_pct is None:
            raise ValueError("a trailing stop needs a stop_loss_pct to start from")
        return self


class OptionsBacktestConfig(Contract):
    underlying: str = Field(min_length=1, max_length=40)
    lot_size: int = Field(gt=0)
    strike_step: float = Field(gt=0)
    legs: tuple[LegConfig, ...] = Field(min_length=1, max_length=8)
    entry_time: time = time(9, 20)
    exit_time: time = time(15, 15)
    expiry_weekday: int = Field(default=1, ge=0, le=4, description="0=Monday … 4=Friday")
    weekdays: frozenset[int] = frozenset({0, 1, 2, 3, 4})
    iv: float = Field(default=0.14, gt=0, le=3, description="Model volatility, annualised")
    rate: float = Field(default=0.065, ge=0, le=0.3)
    strategy_stop_loss: float | None = Field(default=None, gt=0)
    strategy_target: float | None = Field(default=None, gt=0)
    cost_per_order: float = Field(default=20.0, ge=0)
    cost_pct_of_turnover: float = Field(default=0.0007, ge=0, le=0.01)
    slippage_pct: float = Field(default=0.005, ge=0, le=0.1)

    @model_validator(mode="after")
    def times(self) -> OptionsBacktestConfig:
        if not self.entry_time < self.exit_time <= MARKET_CLOSE:
            raise ValueError("entry must be before exit, and exit no later than 15:30")
        if not self.weekdays or not self.weekdays <= {0, 1, 2, 3, 4}:
            raise ValueError("weekdays must be a non-empty subset of Monday-Friday")
        return self


class LegTrade(Contract):
    day: date
    kind: OptionKind
    side: Side
    strike: float
    units: int
    entry_time: datetime
    entry: float
    exit_time: datetime
    exit: float
    reason: str
    gross_pnl: float
    costs: float
    net_pnl: float


class DayResult(Contract):
    day: date
    expiry: date
    spot_at_entry: float
    exit_reason: str
    legs: tuple[LegTrade, ...]
    net_pnl: float


class OptionsBacktestResult(Contract):
    underlying: str
    premium_source: str
    days: tuple[DayResult, ...]
    summary: dict[str, Any]


def round_tick(price: float) -> float:
    return max(TICK, round(round(price / TICK) * TICK, 2))


def next_expiry(day: date, weekday: int) -> date:
    return day + timedelta(days=(weekday - day.weekday()) % 7)


SESSION_MINUTES = 375
MARKET_OPEN = time(9, 15)


def trading_years(at: datetime, expiry: date) -> float:
    """Session minutes left until the expiry close, over 252 sessions of 375 minutes.

    Volatility is measured over trading time, so time to expiry must be too: a
    calendar clock would let overnight hours decay the option while the price
    only moves during the session, and short premium would look far worse than
    the model's own volatility implies. Holidays are not modelled.
    """
    local = at.astimezone(IST)
    today = local.date()
    if expiry < today:
        raise ValueError("expiry is before the bar")
    opened = datetime.combine(today, MARKET_OPEN, IST)
    closed = datetime.combine(today, MARKET_CLOSE, IST)
    now = min(max(local, opened), closed)
    minutes = (closed - now).total_seconds() / 60
    day = today + timedelta(days=1)
    while day <= expiry:
        if day.weekday() < 5:
            minutes += SESSION_MINUTES
        day += timedelta(days=1)
    return max(minutes, 1.0) / (252 * SESSION_MINUTES)


def model_pricer(iv: float, rate: float) -> Pricer:
    def price(kind: OptionKind, strike: float, spot: float, at: datetime, expiry: date) -> float:
        return black_scholes(kind, spot, strike, trading_years(at, expiry), rate, iv).price

    return price


def select_strike(
    rule: StrikeRule,
    kind: OptionKind,
    spot: float,
    step: float,
    premium_at: Callable[[float], float],
) -> float:
    atm = round(spot / step) * step
    sign = 1 if kind == "call" else -1
    if rule.mode == "atm_offset":
        return atm + sign * rule.offset * step
    candidates = [atm + sign * n * step for n in range(-10, 31)]
    target = rule.premium or 0.0
    return min(candidates, key=lambda k: (abs(premium_at(k) - target), abs(k - atm)))


@dataclass
class _OpenLeg:
    config: LegConfig
    strike: float
    units: int
    entry_time: datetime
    entry: float  # fill price after slippage
    stop: float | None
    target: float | None
    re_entries_left: int
    best: float = field(init=False)

    def __post_init__(self) -> None:
        self.best = self.entry

    @property
    def short(self) -> bool:
        return self.config.side is Side.SELL

    def mtm(self, premium: float) -> float:
        sign = -1 if self.short else 1
        return sign * (premium - self.entry) * self.units


class _Day:
    def __init__(
        self, config: OptionsBacktestConfig, pricer: Pricer, day: date, bars: Sequence[Bar]
    ):
        self.c, self.price, self.day, self.bars = config, pricer, day, bars
        self.expiry = next_expiry(day, config.expiry_weekday)
        self.open: list[_OpenLeg] = []
        self.closed: list[LegTrade] = []
        self.pending: list[tuple[LegConfig, int]] = []

    def premium(self, kind: OptionKind, strike: float, spot: float, at: datetime) -> float:
        return round_tick(self.price(kind, strike, spot, at, self.expiry))

    def fill(self, side: Side, premium: float) -> float:
        slip = self.c.slippage_pct
        return round_tick(premium * (1 + slip) if side is Side.BUY else premium * (1 - slip))

    def order_cost(self, price: float, units: int) -> float:
        return self.c.cost_per_order + price * units * self.c.cost_pct_of_turnover

    def enter(self, leg: LegConfig, spot: float, at: datetime, re_entries_left: int) -> None:
        strike = select_strike(
            leg.strike,
            leg.kind,
            spot,
            self.c.strike_step,
            lambda k: self.premium(leg.kind, k, spot, at),
        )
        entry = self.fill(leg.side, self.premium(leg.kind, strike, spot, at))
        short = leg.side is Side.SELL
        stop = target = None
        if leg.stop_loss_pct is not None:
            stop = entry * (1 + leg.stop_loss_pct) if short else entry * (1 - leg.stop_loss_pct)
        if leg.target_pct is not None:
            target = entry * (1 - leg.target_pct) if short else entry * (1 + leg.target_pct)
        units = leg.lots * self.c.lot_size
        self.open.append(_OpenLeg(leg, strike, units, at, entry, stop, target, re_entries_left))

    def close(self, leg: _OpenLeg, premium: float, at: datetime, reason: str) -> None:
        exit_side = Side.BUY if leg.short else Side.SELL
        exit_price = self.fill(exit_side, premium)
        gross = leg.mtm(exit_price)
        costs = self.order_cost(leg.entry, leg.units) + self.order_cost(exit_price, leg.units)
        self.closed.append(
            LegTrade(
                day=self.day,
                kind=leg.config.kind,
                side=leg.config.side,
                strike=leg.strike,
                units=leg.units,
                entry_time=leg.entry_time,
                entry=leg.entry,
                exit_time=at,
                exit=exit_price,
                reason=reason,
                gross_pnl=round(gross, 2),
                costs=round(costs, 2),
                net_pnl=round(gross - costs, 2),
            )
        )
        self.open.remove(leg)
        if reason == "stop_loss" and leg.re_entries_left > 0:
            self.pending.append((leg.config, leg.re_entries_left - 1))

    def trail(self, leg: _OpenLeg, premium: float) -> None:
        every, by = leg.config.trail_every_pct, leg.config.trail_by_pct
        if every is None or by is None or leg.stop is None:
            return
        leg.best = min(leg.best, premium) if leg.short else max(leg.best, premium)
        moved = abs(leg.best - leg.entry) / leg.entry
        steps = int(moved / every + 1e-9)
        if steps <= 0:
            return
        sl_pct = leg.config.stop_loss_pct or 0.0
        shift = steps * by
        if leg.short:
            leg.stop = min(leg.stop, leg.entry * (1 + sl_pct - shift))
        else:
            leg.stop = max(leg.stop, leg.entry * (1 - sl_pct + shift))

    def check_leg(self, leg: _OpenLeg, bar: Bar, at: datetime) -> None:
        kind = leg.config.kind
        call = kind == "call"
        # Premium extremes inside the bar: a call is dearest at the bar high, a put at the low.
        dear = self.premium(kind, leg.strike, bar.high if call else bar.low, at)
        cheap = self.premium(kind, leg.strike, bar.low if call else bar.high, at)
        opening = self.premium(kind, leg.strike, bar.open, at)
        adverse, favourable = (dear, cheap) if leg.short else (cheap, dear)
        # The stop is checked before the target: inside one bar the worse case is assumed.
        if leg.stop is not None:
            hit = adverse >= leg.stop if leg.short else adverse <= leg.stop
            if hit:
                gapped = opening >= leg.stop if leg.short else opening <= leg.stop
                self.close(leg, opening if gapped else leg.stop, at, "stop_loss")
                return
        if leg.target is not None:
            hit = favourable <= leg.target if leg.short else favourable >= leg.target
            if hit:
                gapped = opening <= leg.target if leg.short else opening >= leg.target
                self.close(leg, opening if gapped else leg.target, at, "target")
                return
        self.trail(leg, self.premium(kind, leg.strike, bar.close, at))

    def run(self) -> DayResult | None:
        c = self.c
        started = False
        spot_at_entry = 0.0
        exit_reason = "square_off"
        for bar in self.bars:
            at = bar.time.astimezone(IST)
            now = at.time()
            if not started:
                if now < c.entry_time:
                    continue
                if now >= c.exit_time:
                    return None
                started, spot_at_entry = True, bar.close
                for leg in c.legs:
                    self.enter(leg, bar.close, at, leg.re_entries)
                continue
            if now >= c.exit_time:
                break
            for leg in list(self.open):
                self.check_leg(leg, bar, at)
            for leg_config, left in self.pending:
                self.enter(leg_config, bar.close, at, left)
            self.pending.clear()
            realised = sum(t.net_pnl for t in self.closed)
            mtm = sum(
                leg.mtm(self.premium(leg.config.kind, leg.strike, bar.close, at))
                for leg in self.open
            )
            if c.strategy_stop_loss is not None and realised + mtm <= -c.strategy_stop_loss:
                exit_reason = "strategy_stop_loss"
                break
            if c.strategy_target is not None and realised + mtm >= c.strategy_target:
                exit_reason = "strategy_target"
                break
            if not self.open and not self.pending:
                exit_reason = "all_legs_closed"
                break
        if not started:
            return None
        last = bar
        at = last.time.astimezone(IST)
        for leg in list(self.open):
            premium = self.premium(leg.config.kind, leg.strike, last.close, at)
            self.close(leg, premium, at, exit_reason)
        self.pending.clear()
        return DayResult(
            day=self.day,
            expiry=self.expiry,
            spot_at_entry=spot_at_entry,
            exit_reason=exit_reason,
            legs=tuple(self.closed),
            net_pnl=round(sum(t.net_pnl for t in self.closed), 2),
        )


def _group_by_day(bars: Iterable[Bar]) -> dict[date, list[Bar]]:
    days: dict[date, list[Bar]] = {}
    previous: datetime | None = None
    for bar in bars:
        if previous is not None and bar.time <= previous:
            raise ValueError("bars must be strictly increasing in time")
        previous = bar.time
        days.setdefault(bar.time.astimezone(IST).date(), []).append(bar)
    return days


def summarise(days: Sequence[DayResult]) -> dict[str, Any]:
    pnl = [d.net_pnl for d in days]
    wins = [p for p in pnl if p > 0]
    losses = [p for p in pnl if p < 0]
    equity = peak = drawdown = 0.0
    streak = worst_streak = 0
    for p in pnl:
        equity += p
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        streak = streak + 1 if p < 0 else 0
        worst_streak = max(worst_streak, streak)
    monthly: dict[str, float] = {}
    weekday: dict[str, float] = {}
    names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    for d in days:
        key = f"{d.day:%Y-%m}"
        monthly[key] = round(monthly.get(key, 0.0) + d.net_pnl, 2)
        name = names[d.day.weekday()]
        weekday[name] = round(weekday.get(name, 0.0) + d.net_pnl, 2)
    reasons: dict[str, int] = {}
    for d in days:
        for t in d.legs:
            reasons[t.reason] = reasons.get(t.reason, 0) + 1
    return {
        "days_traded": len(pnl),
        "net_pnl": round(sum(pnl), 2),
        "total_costs": round(sum(t.costs for d in days for t in d.legs), 2),
        "win_days": len(wins),
        "loss_days": len(losses),
        "win_rate": round(len(wins) / len(pnl), 4) if pnl else None,
        "average_win_day": round(fmean(wins), 2) if wins else None,
        "average_loss_day": round(fmean(losses), 2) if losses else None,
        "best_day": max(pnl) if pnl else None,
        "worst_day": min(pnl) if pnl else None,
        "expectancy_per_day": round(fmean(pnl), 2) if pnl else None,
        "profit_factor": round(sum(wins) / -sum(losses), 3) if losses else None,
        "max_drawdown": round(drawdown, 2),
        "max_consecutive_loss_days": worst_streak,
        "monthly": monthly,
        "by_weekday": weekday,
        "leg_exits": reasons,
    }


def run_options_backtest(
    config: OptionsBacktestConfig,
    bars: Iterable[Bar],
    pricer: Pricer | None = None,
    premium_source: str | None = None,
) -> OptionsBacktestResult:
    if pricer is None:
        pricer = model_pricer(config.iv, config.rate)
        premium_source = f"model: Black-Scholes at fixed IV {config.iv:.2%} (not traded prices)"
    results = []
    for day, day_bars in sorted(_group_by_day(bars).items()):
        if day.weekday() not in config.weekdays:
            continue
        result = _Day(config, pricer, day, day_bars).run()
        if result is not None:
            results.append(result)
    return OptionsBacktestResult(
        underlying=config.underlying,
        premium_source=premium_source or "custom pricer",
        days=tuple(results),
        summary=summarise(results),
    )
