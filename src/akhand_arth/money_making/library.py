"""Strategy library: one explicit, testable rule per entry, grouped by strategy department.

Each rule looks at the closed bar i only and says whether to enter at the next open.
Stops are ATR-based and trail on closes (no fixed-percent stop or target). These are
hypotheses until the validation pipeline says otherwise.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .features import Series

Rule = Callable[[Series, int], bool]
Exit = Callable[[Series, int], bool]


@dataclass(frozen=True)
class StrategyDef:
    name: str
    department: str
    side: str  # "long" or "short"
    rule: Rule
    stop_atr: float = 2.5
    trail_atr: float = 3.0
    max_hold: int = 60
    exit_rule: Exit | None = None
    needs: tuple[str, ...] = ()
    description: str = ""
    target_r: float | None = None  # fixed target in multiples of the stop distance

    @property
    def sign(self) -> int:
        return 1 if self.side == "long" else -1


def _ok(*values: float) -> bool:
    return all(v == v for v in values)


def _x(s: Series, key: str, i: int) -> float:
    return s.ind[key][i]


# ---- rules -----------------------------------------------------------------------------------


def trend_ema_cross(s: Series, i: int) -> bool:
    e20, e50, e200 = _x(s, "ema20", i), _x(s, "ema50", i), _x(s, "ema200", i)
    p20, p50 = _x(s, "ema20", i - 1), _x(s, "ema50", i - 1)
    return _ok(e20, e50, e200, p20, p50) and p20 <= p50 and e20 > e50 and s.close[i] > e200


def breakout_55(s: Series, i: int) -> bool:
    hh, vol = _x(s, "hh55", i), _x(s, "vol20", i)
    return _ok(hh, vol) and vol > 0 and s.close[i] > hh and s.volume[i] > 1.5 * vol


def breakdown_55(s: Series, i: int) -> bool:
    ll, vol, e200 = _x(s, "ll55", i), _x(s, "vol20", i), _x(s, "ema200", i)
    return (
        _ok(ll, vol, e200)
        and vol > 0
        and s.close[i] < ll
        and s.volume[i] > 1.5 * vol
        and s.close[i] < e200
    )


def momentum_rsi(s: Series, i: int) -> bool:
    r, p, e50, roc = _x(s, "rsi14", i), _x(s, "rsi14", i - 1), _x(s, "ema50", i), _x(s, "roc120", i)
    return _ok(r, p, e50, roc) and p < 60 <= r and s.close[i] > e50 and roc > 0.10


def momentum_short(s: Series, i: int) -> bool:
    r, p, e50, e200 = (
        _x(s, "rsi14", i),
        _x(s, "rsi14", i - 1),
        _x(s, "ema50", i),
        _x(s, "ema200", i),
    )
    return _ok(r, p, e50, e200) and p > 40 >= r and s.close[i] < e50 < e200


def pullback_ema20(s: Series, i: int) -> bool:
    e20, e50, e200, r = _x(s, "ema20", i), _x(s, "ema50", i), _x(s, "ema200", i), _x(s, "rsi14", i)
    return (
        _ok(e20, e50, e200, r)
        and e50 > e200
        and s.close[i] > e50
        and s.low[i] <= e20 < s.close[i]
        and s.close[i] > s.open[i]
        and 40 <= r <= 60
    )


def meanrev_rsi2(s: Series, i: int) -> bool:
    r, e200 = _x(s, "rsi2", i), _x(s, "ema200", i)
    return _ok(r, e200) and s.close[i] > e200 and r < 10


def _above_sma5(s: Series, j: int) -> bool:
    m = _x(s, "sma5", j)
    return _ok(m) and s.close[j] > m


def range_bollinger(s: Series, i: int) -> bool:
    adx, lo = _x(s, "adx", i), _x(s, "bb_lo", i)
    return _ok(adx, lo) and adx < 20 and s.close[i] < lo


def _above_sma20(s: Series, j: int) -> bool:
    m = _x(s, "sma20", j)
    return _ok(m) and s.close[j] > m


def nr7_breakout(s: Series, i: int) -> bool:
    e50 = _x(s, "ema50", i)
    return (
        _ok(e50) and s.ind["nr7"][i - 1] == 1.0 and s.close[i] > s.high[i - 1] and s.close[i] > e50
    )


def squeeze_breakout(s: Series, i: int) -> bool:
    w, m, up = _x(s, "bb_width", i - 1), _x(s, "bbw_min120", i - 1), _x(s, "bb_up", i)
    return _ok(w, m, up) and w <= m * 1.05 and s.close[i] > up


def gap_up_continuation(s: Series, i: int) -> bool:
    vol = _x(s, "vol20", i)
    return (
        _ok(vol)
        and vol > 0
        and s.open[i] > s.high[i - 1] * 1.02
        and s.close[i] > s.open[i]
        and s.volume[i] > 2 * vol
    )


def liquidity_sweep_reversal(s: Series, i: int) -> bool:
    ll, e200 = _x(s, "ll20", i), _x(s, "ema200", i)
    return (
        _ok(ll, e200)
        and s.low[i] < ll < s.close[i]
        and s.close[i] > s.open[i]
        and s.close[i] > e200
    )


def delivery_accumulation(s: Series, i: int) -> bool:
    d, d20, hh, e50 = (
        _x(s, "dlv_pct", i),
        _x(s, "dlv_pct20", i),
        _x(s, "hh20", i),
        _x(s, "ema50", i),
    )
    return (
        _ok(d, d20, hh, e50) and d20 > 0 and d > 1.3 * d20 and s.close[i] > hh and s.close[i] > e50
    )


def swing_100d_breakout(s: Series, i: int) -> bool:
    hh, e50, e200, p50 = (
        _x(s, "hh100", i),
        _x(s, "ema50", i),
        _x(s, "ema200", i),
        _x(s, "ema50", i - 5),
    )
    return _ok(hh, e50, e200, p50) and s.close[i] > hh and e50 > e200 and e50 > p50


def choch_reversal(s: Series, i: int) -> bool:
    """Change of character: a falling short trend (EMA20 < EMA50) broken by a 20-day high."""
    hh, e20, e50 = _x(s, "hh20", i), _x(s, "ema20", i), _x(s, "ema50", i)
    return _ok(hh, e20, e50) and e20 < e50 and s.close[i] > hh


def make_relative_strength(market: Series) -> Rule:
    """Stock's 6-month return beats the market's by 20 points and it makes a 20-day high."""

    def rule(s: Series, i: int) -> bool:
        roc, hh = _x(s, "roc120", i), _x(s, "hh20", i)
        j = market.index_on_or_before(s.dates[i])
        if j is None or not _ok(roc, hh):
            return False
        m = market.ind["roc120"][j]
        return _ok(m) and roc - m > 0.20 and s.close[i] > hh

    return rule


def build_library(market: Series) -> list[StrategyDef]:
    return [
        StrategyDef(
            "trend_ema_cross",
            "Trend Following",
            "long",
            trend_ema_cross,
            3,
            3.5,
            120,
            description="EMA20 crosses above EMA50, price above EMA200",
        ),
        StrategyDef(
            "breakout_55",
            "Breakout",
            "long",
            breakout_55,
            2.5,
            3,
            60,
            description="Close above 55-day high on 1.5x average volume",
        ),
        StrategyDef(
            "breakdown_55",
            "Breakdown",
            "short",
            breakdown_55,
            2.5,
            3,
            40,
            description="Close below 55-day low on 1.5x volume, below EMA200 (futures)",
        ),
        StrategyDef(
            "momentum_rsi",
            "Momentum",
            "long",
            momentum_rsi,
            2.5,
            3,
            40,
            description="RSI14 crosses 60, above EMA50, 6-month return > 10%",
        ),
        StrategyDef(
            "momentum_short",
            "Momentum",
            "short",
            momentum_short,
            2.5,
            3,
            30,
            description="RSI14 crosses below 40 in a downtrend (futures)",
        ),
        StrategyDef(
            "pullback_ema20",
            "Pullback",
            "long",
            pullback_ema20,
            2.5,
            3,
            30,
            description="Uptrend dip to EMA20 that closes back above it",
        ),
        StrategyDef(
            "meanrev_rsi2",
            "Mean Reversion",
            "long",
            meanrev_rsi2,
            3,
            4,
            10,
            _above_sma5,
            description="RSI2 < 10 above EMA200; exit on close above SMA5",
        ),
        StrategyDef(
            "range_bollinger",
            "Range Trading",
            "long",
            range_bollinger,
            2.5,
            4,
            15,
            _above_sma20,
            description="ADX < 20, close below lower Bollinger; exit at SMA20",
        ),
        StrategyDef(
            "nr7_breakout",
            "Volatility Contraction",
            "long",
            nr7_breakout,
            2,
            2.5,
            20,
            description="Close above the high of an NR7 day, above EMA50",
        ),
        StrategyDef(
            "squeeze_breakout",
            "Volatility Contraction",
            "long",
            squeeze_breakout,
            2.5,
            3,
            40,
            description="Bollinger width at a 6-month low, then close above upper band",
        ),
        StrategyDef(
            "gap_up_continuation",
            "Event-Based",
            "long",
            gap_up_continuation,
            2,
            2.5,
            10,
            description="Gap > 2% above prior high, green close, 2x volume",
        ),
        StrategyDef(
            "liquidity_sweep_reversal",
            "Institutional Footprint",
            "long",
            liquidity_sweep_reversal,
            2,
            3,
            20,
            description="Low sweeps the 20-day low, closes back above it, above EMA200",
        ),
        StrategyDef(
            "delivery_accumulation",
            "Smart Money",
            "long",
            delivery_accumulation,
            2.5,
            3,
            40,
            needs=("delivery",),
            description="Delivery % > 1.3x its 20-day average on a 20-day high",
        ),
        StrategyDef(
            "swing_100d_breakout",
            "Swing / Positional",
            "long",
            swing_100d_breakout,
            3,
            4,
            250,
            description="Close above 100-day high with EMA50 > EMA200 and rising",
        ),
        StrategyDef(
            "choch_reversal",
            "Reversal",
            "long",
            choch_reversal,
            2.5,
            3,
            40,
            description="Short downtrend (EMA20 < EMA50) broken by a 20-day high",
        ),
        StrategyDef(
            "relative_strength",
            "Sector Rotation / RS",
            "long",
            make_relative_strength(market),
            2.5,
            3,
            60,
            description="6-month return beats Nifty by 20 points, at a 20-day high",
        ),
    ]


# Departments from the blueprint that daily OHLCV cannot test honestly (no option-price,
# order-book or paired-basis history here). They stay inactive until real data exists.
NOT_TESTABLE = {
    "Options Directional": "historical option premiums not available",
    "Options Spreads": "historical option premiums not available",
    "Volatility (IV, Vega, Gamma)": "historical implied volatility not available",
    "Arbitrage": "historical futures basis / paired quotes not available",
    "AI / Quant (ML)": "needs a separate labelled-data study; not a single rule",
}

LIBRARY: list[StrategyDef] = []  # filled by build_library(market) at run time
