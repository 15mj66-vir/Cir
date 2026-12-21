"""Intraday Nifty option strategies: buying, selling, expiry-day gamma blast and scalping.

Every rule reads closed bars only; the fill is the real option price at the next minute's open.
Rules and parameters were fixed before the first run and were not tuned on the results.
Paper research only: nothing here can place an order.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from math import sqrt

from ..contracts import RiskRequest, Side
from ..costs import CostSchedule
from ..risk import evaluate_risk
from .engine import Trade
from .features import _adx, _ema, _wilder

MINUTES = 375  # 09:15 to 15:29
BAR = 5
BARS = MINUTES // BAR
STEP = 50  # Nifty strike interval
NaN = float("nan")
Contract = tuple[int, str]  # (strike, "C" or "P")


def minute(hour: int, mins: int) -> int:
    return hour * 60 + mins - (9 * 60 + 15)


@dataclass
class OptionBars:
    """One contract's minute bars for a day; NaN where nothing traded."""

    open: list[float]
    high: list[float]
    low: list[float]
    close: list[float]
    volume: list[float]
    oi: list[float]


@dataclass
class Day:
    day: date
    expiry: date
    open: list[float]
    high: list[float]
    low: list[float]
    close: list[float]
    options: dict[Contract, OptionBars] = field(default_factory=dict)

    @property
    def is_expiry(self) -> bool:
        return self.day == self.expiry


@dataclass
class Context:
    """Day plus indicators. Lists named `g*` run across all days; index = `base` + bar number."""

    d: Day
    base: int
    gopen: list[float]
    ghigh: list[float]
    glow: list[float]
    gclose: list[float]
    ema20: list[float]
    ema50: list[float]
    atr: list[float]
    adx: list[float]
    volume: list[float]  # near-the-money option volume per 5-minute bar, today
    flow: list[float]  # (bullish - bearish) / total option volume per bar, -1 to 1, today
    vwap: list[float]  # index VWAP weighted by option volume (the index itself has none)
    vwap_sd: list[float]
    noise: list[float]  # 14-day average absolute move from the open at each bar's close
    prev_high: float
    prev_low: float
    prev_close: float
    day_atr: float


def _near(d: Day, spot: float, width: int = 3) -> list[Contract]:
    atm = round(spot / STEP) * STEP
    keys = [(atm + k * STEP, kind) for k in range(-width, width + 1) for kind in "CP"]
    return [k for k in keys if k in d.options]


def build_contexts(days: Sequence[Day], warmup: int = 15) -> list[Context]:
    o: list[float] = []
    h: list[float] = []
    lo: list[float] = []
    c: list[float] = []
    for d in days:
        for k in range(BARS):
            a, b = k * BAR, (k + 1) * BAR
            o.append(d.open[a])
            h.append(max(d.high[a:b]))
            lo.append(min(d.low[a:b]))
            c.append(d.close[b - 1])
    tr = [h[i] - lo[i] for i in range(len(c))]  # overnight gaps are not intraday range
    shared = (o, h, lo, c, _ema(c, 20), _ema(c, 50), _wilder(tr, 14), _adx(h, lo, c))
    out = []
    moves: list[list[float]] = []
    ranges: list[float] = []
    for n, d in enumerate(days):
        base = n * BARS
        closes = c[base : base + BARS]
        if n >= warmup:
            p = days[n - 1]
            volume, flow, vwap, sd = _flow(d, h, lo, c, base)
            out.append(
                Context(
                    d,
                    base,
                    *shared,
                    volume,
                    flow,
                    vwap,
                    sd,
                    [sum(m[k] for m in moves[-14:]) / 14 for k in range(BARS)],
                    max(p.high),
                    min(p.low),
                    p.close[-1],
                    sum(ranges[-14:]) / 14,
                )
            )
        moves.append([abs(x / d.open[0] - 1) for x in closes])
        prev = days[n - 1].close[-1] if n else d.open[0]
        ranges.append(max(*d.high, prev) - min(*d.low, prev))
    return out


def _flow(d: Day, h: list[float], lo: list[float], c: list[float], base: int):
    """A volume proxy for order flow; true bid/ask flow needs tick data we do not have."""
    volume, flow, vwap, sd = [], [], [], []
    pv = v = pv2 = 0.0
    for k in range(BARS):
        a, b = k * BAR, (k + 1) * BAR
        total = signed = 0.0
        for key in _near(d, d.close[b - 1]):
            bars = d.options[key]
            for m in range(a, b):
                q = bars.volume[m]
                if not q or q != q or bars.close[m] != bars.close[m]:
                    continue
                total += q
                move = bars.close[m] - bars.open[m]
                if move:
                    signed += q * (1 if (move > 0) == (key[1] == "C") else -1)
        volume.append(total)
        flow.append(signed / total if total else 0.0)
        typical = (h[base + k] + lo[base + k] + c[base + k]) / 3
        w = total or 1.0
        pv, v, pv2 = pv + typical * w, v + w, pv2 + typical * typical * w
        mean = pv / v
        vwap.append(mean)
        sd.append(sqrt(max(pv2 / v - mean * mean, 0.0)))
    return volume, flow, vwap, sd


# ---- directional rules: +1 buys a call, -1 buys a put, 0 waits -----------------------------------

Rule = Callable[[Context, int], int]


def orb_15(x: Context, k: int) -> int:
    """Close outside the 09:15-09:30 range."""
    hi, lo, c = max(x.d.high[:15]), min(x.d.low[:15]), x.gclose[x.base + k]
    return (c > hi) - (c < lo)


def _pullback(x: Context, k: int, need_adx: float) -> int:
    i = x.base + k
    e, o, h, lo, c = x.ema20[i], x.gopen[i], x.ghigh[i], x.glow[i], x.gclose[i]
    if not x.adx[i] > need_adx:
        return 0
    if e > x.ema50[i] and x.glow[i - 1] > x.ema20[i - 1] and lo <= e < c and c > o:
        return 1
    if e < x.ema50[i] and x.ghigh[i - 1] < x.ema20[i - 1] and h >= e > c and c < o:
        return -1
    return 0


def trend_pullback(x: Context, k: int) -> int:
    """First touch of EMA20 in an EMA20/50 trend, on the VWAP side, closing back with the trend."""
    s = _pullback(x, k, 0)
    return s if s * (x.gclose[x.base + k] - x.vwap[k]) > 0 else 0


def day_extreme_breakout(x: Context, k: int) -> int:
    """Close beyond the day's high or low after at least an hour without a new extreme."""
    b, c = x.base, x.gclose[x.base + k]
    if k < 15:
        return 0
    highs, lows = x.ghigh[b : b + k], x.glow[b : b + k]
    if c > max(highs) and max(highs[-12:]) < max(highs):
        return 1
    if c < min(lows) and min(lows[-12:]) > min(lows):
        return -1
    return 0


def last_half_hour_momentum(x: Context, k: int) -> int:
    """Gao, Han, Li & Zhou (2018): the first half-hour's return points to the last half-hour."""
    r = x.gclose[x.base + 5] - x.prev_close
    return (r > 0) - (r < 0)


def scalp_noise_breakout(x: Context, k: int) -> int:
    """Zarattini, Aziz & Barbon (2024): price leaves the 14-day 'noise area' around the open."""
    c, p, n = x.gclose[x.base + k], x.gclose[x.base + k - 1], x.noise
    op, pc = x.d.open[0], x.prev_close
    up, dn = max(op, pc), min(op, pc)
    if c > up * (1 + n[k]) and p <= up * (1 + n[k - 1]) and c > x.vwap[k]:
        return 1
    if c < dn * (1 - n[k]) and p >= dn * (1 - n[k - 1]) and c < x.vwap[k]:
        return -1
    return 0


def scalp_vwap_reversion(x: Context, k: int) -> int:
    """Stretched past 2 standard deviations from VWAP, then a close back inside, in no trend."""
    i = x.base + k
    if not x.adx[i] < 25:
        return 0
    c, p = x.gclose[i], x.gclose[i - 1]
    if p < x.vwap[k - 1] - 2 * x.vwap_sd[k - 1] and c > x.vwap[k] - 2 * x.vwap_sd[k]:
        return 1
    if p > x.vwap[k - 1] + 2 * x.vwap_sd[k - 1] and c < x.vwap[k] + 2 * x.vwap_sd[k]:
        return -1
    return 0


def scalp_liquidity_sweep(x: Context, k: int) -> int:
    """Raschke & Connors 'Turtle Soup' intraday: a known high/low is swept, then reclaimed."""
    i = x.base + k
    h, lo, o, c = x.ghigh[i], x.glow[i], x.gopen[i], x.gclose[i]
    first = x.base
    lows = (x.prev_low, min(x.glow[first : first + 6]))
    highs = (x.prev_high, max(x.ghigh[first : first + 6]))
    if c > o and any(lo < v < c and x.gclose[i - 1] > v for v in lows):
        return 1
    if c < o and any(h > v > c and x.gclose[i - 1] < v for v in highs):
        return -1
    return 0


def scalp_holy_grail(x: Context, k: int) -> int:
    """Raschke & Connors 'Holy Grail': ADX above 30, first pullback to the 20 EMA."""
    return _pullback(x, k, 30)


def scalp_order_flow(x: Context, k: int) -> int:
    """30-minute range break with heavy volume and one-sided option flow (volume proxy)."""
    i = x.base + k
    avg = sum(x.volume[k - 6 : k]) / 6
    if k < 6 or avg <= 0 or x.volume[k] < 1.5 * avg:
        return 0
    c = x.gclose[i]
    if c > max(x.ghigh[i - 6 : i]) and x.flow[k] > 0.2:
        return 1
    if c < min(x.glow[i - 6 : i]) and x.flow[k] < -0.2:
        return -1
    return 0


def gamma_range_break(x: Context, k: int) -> int:
    """Expiry afternoon: close outside the previous 90 minutes' range."""
    i = x.base + k
    c = x.gclose[i]
    return (c > max(x.ghigh[i - 18 : i])) - (c < min(x.glow[i - 18 : i]))


def _close(d: Day, key: Contract, m: int, back: int = 5) -> float:
    """Last traded price at or shortly before minute m."""
    bars = d.options.get(key)
    if bars is None:
        return NaN
    for j in range(m, max(m - back, -1), -1):
        if bars.close[j] == bars.close[j]:
            return bars.close[j]
    return NaN


def gamma_straddle_expansion(x: Context, k: int) -> int:
    """Expiry afternoon: the ATM straddle starts gaining value instead of decaying, and price
    breaks its last 30 minutes' range."""
    i = x.base + k
    strike = round(x.gclose[i] / STEP) * STEP

    def straddle(m: int) -> float:
        return _close(x.d, (strike, "C"), m) + _close(x.d, (strike, "P"), m)

    now = straddle((k + 1) * BAR - 1)
    low = min((v for j in range(1, 7) if (v := straddle((k + 1 - j) * BAR - 1)) == v), default=NaN)
    if not now > 1.10 * low:
        return 0
    c = x.gclose[i]
    return (c > max(x.ghigh[i - 6 : i])) - (c < min(x.glow[i - 6 : i]))


def gamma_oi_unwinding(x: Context, k: int) -> int:
    """Expiry afternoon: price crosses the heaviest open-interest strike while its writers cover."""
    m, i = (k + 1) * BAR - 1, x.base + k
    c, p = x.gclose[i], x.gclose[i - 1]
    for kind, sign in (("C", 1), ("P", -1)):
        near = [q for q in _near(x.d, c, 5) if q[1] == kind]
        oi = {q: x.d.options[q].oi[m - 15] for q in near}
        oi = {q: v for q, v in oi.items() if v == v and v > 0}
        if not oi:
            continue
        wall = max(oi, key=lambda q: oi[q])
        now = x.d.options[wall].oi[m]
        crossed = sign * (c - wall[0]) > 0 >= sign * (p - wall[0])
        if crossed and now < 0.97 * oi[wall]:  # False when open interest is missing (NaN)
            return sign
    return 0


# ---- strategy tables -----------------------------------------------------------------------------


@dataclass(frozen=True)
class BuyDef:
    """Buys one option. Stop and trail are index ATR (5-minute, 14 bars) turned into premium."""

    name: str
    group: str
    rule: Rule
    first: int  # earliest and latest signal minute
    last: int
    stop_atr: float
    trail_atr: float
    max_hold: int  # minutes
    per_day: int = 1
    otm: int = 0  # strikes out of the money
    expiry_only: bool = False
    square_off: int = minute(15, 15)
    target_vwap: bool = False


@dataclass(frozen=True)
class SellDef:
    """Sells a hedged structure. Distances and the stop are fractions of the 14-day ATR."""

    name: str
    group: str
    legs: Callable[[Context, int], list[tuple[Contract, int]]]
    entry: int
    stop_day_atr: float
    expiry_only: bool = False
    square_off: int = minute(15, 15)


def _strike(x: float) -> int:
    return round(x / STEP) * STEP


def _iron(short: float, wing: float):
    def legs(x: Context, m: int) -> list[tuple[Contract, int]]:
        spot, a = x.d.close[m], x.day_atr
        up, dn = _strike(spot + short * a), _strike(spot - short * a)
        w = max(_strike(wing * a), 2 * STEP)
        return [((up, "C"), -1), ((dn, "P"), -1), ((up + w, "C"), 1), ((dn - w, "P"), 1)]

    return legs


def _trend_credit(x: Context, m: int) -> list[tuple[Contract, int]]:
    k = (m + 1) // BAR - 1
    i, atm = x.base + k, _strike(x.d.close[m])
    c, w = x.gclose[i], max(_strike(0.8 * x.day_atr), 2 * STEP)
    if x.ema20[i] > x.ema50[i] and c > x.vwap[k]:
        return [((atm, "P"), -1), ((atm - w, "P"), 1)]
    if x.ema20[i] < x.ema50[i] and c < x.vwap[k]:
        return [((atm, "C"), -1), ((atm + w, "C"), 1)]
    return []


T = minute
BUYING = [
    BuyDef("buy_orb_15m", "Option Buying", orb_15, T(9, 34), T(13, 0), 2, 3, 360),
    BuyDef("buy_trend_pullback", "Option Buying", trend_pullback, T(9, 44), T(14, 0), 2, 3, 360),
    BuyDef(
        "buy_day_breakout", "Option Buying", day_extreme_breakout, T(10, 30), T(14, 30), 2, 3, 360
    ),
    BuyDef(
        "buy_last_half_hour",
        "Option Buying",
        last_half_hour_momentum,
        T(14, 59),
        T(14, 59),
        2,
        3,
        30,
        square_off=T(15, 27),
    ),
]
SCALPING = [
    BuyDef(n, "Scalping", r, T(9, 44), T(14, 45), 1.5, 1.5, 30, 3, target_vwap=t)
    for n, r, t in (
        ("scalp_noise_breakout", scalp_noise_breakout, False),
        ("scalp_vwap_reversion", scalp_vwap_reversion, True),
        ("scalp_liquidity_sweep", scalp_liquidity_sweep, False),
        ("scalp_holy_grail", scalp_holy_grail, False),
        ("scalp_order_flow", scalp_order_flow, False),
    )
]
GAMMA = [
    BuyDef(n, "Gamma Blast", r, T(13, 29), T(15, 0), 1.5, 2.5, 120, 1, 1, True, T(15, 20))
    for n, r in (
        ("gamma_range_break", gamma_range_break),
        ("gamma_straddle_expansion", gamma_straddle_expansion),
        ("gamma_oi_unwinding", gamma_oi_unwinding),
    )
]
SELLING = [
    SellDef("sell_920_straddle", "Option Selling", _iron(0, 1.2), T(9, 19), 0.15),
    SellDef("sell_strangle", "Option Selling", _iron(0.6, 0.8), T(9, 19), 0.10),
    SellDef("sell_expiry_condor", "Option Selling", _iron(0.4, 0.8), T(9, 19), 0.10, True),
    SellDef("sell_trend_credit_spread", "Option Selling", _trend_credit, T(10, 14), 0.15),
]
DIRECTIONAL = [*BUYING, *SCALPING, *GAMMA]
ALL = [*DIRECTIONAL, *SELLING]


# ---- execution -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Fills:
    """Premium slippage per side: the larger of a few ticks and a fraction of the premium."""

    costs: CostSchedule
    lot: int = 65
    capital: float = 2_000_000
    min_slip: float = 0.15
    slip_rate: float = 0.003
    multiple: float = 1.0  # 2.0 for the stress test

    def slip(self, price: float) -> float:
        return self.multiple * max(self.min_slip, self.slip_rate * price)

    def lots(self, entry: float, stop: float, side: Side, prices: Sequence[float]):
        """Existing risk gate: 0.5% planned risk with every leg's costs inside the ceiling."""
        per_unit = sum(2 * self.slip(p) + self.costs.fees_per_unit(p, p) for p in prices)
        return evaluate_risk(
            RiskRequest(
                capital=self.capital,
                entry_price=entry,
                stop_price=stop,
                side=side,
                quantity_multiplier=self.lot,
                estimated_round_trip_cost=len(prices) * self.costs.fixed_round_trip,
                estimated_cost_per_unit=per_unit,
            )
        )

    def leg_pnl(self, raw_in: float, raw_out: float, sign: int, units: float) -> float:
        a = raw_in + sign * self.slip(raw_in)
        b = max(raw_out - sign * self.slip(raw_out), 0.0)
        buy, sell = (a, b) if sign > 0 else (b, a)
        fees = self.costs.fees_per_unit(buy, sell) * units + self.costs.fixed_round_trip
        return (sell - buy) * units - fees


def walk_buy(x: Context, st: BuyDef, k: int, sign: int, f: Fills) -> Trade | None:
    """Buy at the open of the minute after bar k; follow stop, trail, target and time exits."""
    d, m = x.d, (k + 1) * BAR
    atr = x.atr[x.base + k]
    if m >= st.square_off or not atr > 0:
        return None
    kind = "C" if sign > 0 else "P"
    key = (_strike(d.close[m - 1]) + sign * st.otm * STEP, kind)
    bars = d.options.get(key)
    if bars is None or not bars.open[m] > 0:
        return None  # no trade printed in the fill minute
    raw = bars.open[m]
    # An at-the-money option moves about half the index; never risk more than half the premium.
    dist = min(max(0.5 * st.stop_atr * atr, 2 * f.slip(raw)), 0.5 * raw)
    trail = dist * st.trail_atr / st.stop_atr
    stop = raw - dist
    dec = f.lots(raw, stop, Side.BUY, [raw])
    if not dec.allowed:
        return None
    end = min(m + st.max_hold, st.square_off)
    last = raw
    out, why, j = NaN, "", m
    for j in range(m, end + 1):
        if bars.close[j] == bars.close[j]:
            if bars.low[j] <= stop:
                out, why = (bars.open[j] if j > m and bars.open[j] < stop else stop), "stop"
                break
            last = bars.close[j]
            stop = max(stop, last - trail)
        if st.target_vwap and sign * (d.close[j] - x.vwap[j // BAR - 1]) >= 0:
            out, why = last, "vwap target"
            break
    else:
        out, why = last, "time"
    net = f.leg_pnl(raw, out, 1, dec.units)
    side = "long" if sign > 0 else "short"
    return Trade(
        f"NIFTY {key[0]}{kind}E", st.name, side, d.day, d.day, raw, out, dec.units, net,
        dec.estimated_loss, why, m, j,
    )  # fmt: skip


def run_buy(x: Context, st: BuyDef, f: Fills) -> list[Trade]:
    if st.expiry_only and not x.d.is_expiry:
        return []
    trades: list[Trade] = []
    k = max((st.first + 1 + BAR - 1) // BAR - 1, 1)
    while (k + 1) * BAR - 1 <= st.last and len(trades) < st.per_day:
        sign = st.rule(x, k)
        t = walk_buy(x, st, k, sign, f) if sign else None
        if t is not None:
            trades.append(t)
            k = max(k + 1, t.exit_index // BAR)
        else:
            k += 1
    return trades


def run_sell(x: Context, st: SellDef, f: Fills) -> list[Trade]:
    """Sell the structure; the stop is checked on minute closes and filled a minute later."""
    d = x.d
    if st.expiry_only and not d.is_expiry:
        return []
    legs = st.legs(x, st.entry)
    m = st.entry + 1
    if not legs or any(k not in d.options for k, _ in legs):
        return []
    opens = [d.options[k].open[m] for k, _ in legs]
    if not all(p > 0 for p in opens):
        return []
    credit = -sum(s * p for (_, s), p in zip(legs, opens, strict=True))
    dist = st.stop_day_atr * x.day_atr
    if credit <= 0 or dist <= 0:
        return []
    dec = f.lots(credit, credit + dist, Side.SELL, opens)
    if not dec.allowed:
        return []
    marks, why, stopped = list(opens), "time", False
    j = m
    for j in range(m, st.square_off + 1):
        for n, (k, _) in enumerate(legs):
            bars = d.options[k]
            price = bars.open[j] if stopped and bars.open[j] == bars.open[j] else bars.close[j]
            if price == price:
                marks[n] = price
        if stopped:
            break
        value = -sum(s * p for (_, s), p in zip(legs, marks, strict=True))
        if value >= credit + dist:
            stopped, why = True, "stop"
    net = sum(
        f.leg_pnl(a, b, s, dec.units) for (_, s), a, b in zip(legs, opens, marks, strict=True)
    )
    value = -sum(s * p for (_, s), p in zip(legs, marks, strict=True))
    name = "/".join(f"{'+' if s > 0 else '-'}{k[0]}{k[1]}E" for k, s in legs)
    return [
        Trade(name, st.name, "short", d.day, d.day, credit, value, dec.units, net,
              dec.estimated_loss, why, m, j)
    ]  # fmt: skip


def run(contexts: Sequence[Context], st: BuyDef | SellDef, f: Fills) -> list[Trade]:
    one = run_buy if isinstance(st, BuyDef) else run_sell
    return [t for x in contexts for t in one(x, st, f)]
