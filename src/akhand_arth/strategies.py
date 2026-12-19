"""Three benchmark setups as explicit rules. They are hypotheses, not validated edges.

"Institutional confirmation" is only a volume proxy here: bars cannot identify who traded.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import fmean

from .contracts import Contract, Side
from .indicators import Regime, atr, classify_regime, sma
from .market_data import Bar


class Signal(Contract):
    side: Side
    stop_distance: float
    reason: str


Rule = Callable[[Sequence[Bar]], Signal | None]


@dataclass(frozen=True)
class Strategy:
    name: str
    version: str
    lookback: int
    rule: Rule


def _volume_ratio(bars: Sequence[Bar], n: int = 20) -> float:
    base = fmean(b.volume for b in bars[-n - 1 : -1])
    return bars[-1].volume / base if base else 0.0


def trend_pullback(atr_mult: float = 2.0, volume_mult: float = 1.2) -> Strategy:
    def rule(bars: Sequence[Bar]) -> Signal | None:
        last, prev = bars[-1], bars[-2]
        fast = sma([b.close for b in bars], 10)
        regime = classify_regime(bars[:-3])
        if _volume_ratio(bars) < volume_mult:
            return None
        dipped = min(b.low for b in bars[-4:-1]) <= fast
        popped = max(b.high for b in bars[-4:-1]) >= fast
        distance = atr_mult * atr(bars)
        if regime is Regime.UP and dipped and last.close > max(fast, prev.high):
            return Signal(side=Side.BUY, stop_distance=distance, reason="uptrend pullback resumed")
        if regime is Regime.DOWN and popped and last.close < min(fast, prev.low):
            return Signal(side=Side.SELL, stop_distance=distance, reason="downtrend bounce failed")
        return None

    return Strategy("trend-pullback", "1", 60, rule)


def liquidity_sweep(atr_mult: float = 2.0, window: int = 20) -> Strategy:
    def rule(bars: Sequence[Bar]) -> Signal | None:
        last, prior = bars[-1], bars[-window - 1 : -1]
        low, high = min(b.low for b in prior), max(b.high for b in prior)
        middle = (last.high + last.low) / 2
        distance = atr_mult * atr(bars)
        if last.low < low < last.close and last.close > middle:
            return Signal(side=Side.BUY, stop_distance=distance, reason="low swept, reclaimed")
        if last.high > high > last.close and last.close < middle:
            return Signal(side=Side.SELL, stop_distance=distance, reason="high swept, lost")
        return None

    return Strategy("liquidity-sweep", "1", 60, rule)


def breakout_retest(atr_mult: float = 2.0, volume_mult: float = 1.5, window: int = 20) -> Strategy:
    def rule(bars: Sequence[Bar]) -> Signal | None:
        last, distance = bars[-1], atr_mult * atr(bars)
        for age in range(2, 6):  # breakout happened 1 to 4 bars before this one
            brk, prior = bars[-age], bars[-age - window : -age]
            base = fmean(b.volume for b in prior)
            if not base or brk.volume < volume_mult * base:
                continue
            high, low = max(b.high for b in prior), min(b.low for b in prior)
            if brk.close > high and last.low <= high < last.close and last.close > last.open:
                return Signal(side=Side.BUY, stop_distance=distance, reason="breakout held")
            if brk.close < low and last.high >= low > last.close and last.close < last.open:
                return Signal(side=Side.SELL, stop_distance=distance, reason="breakdown held")
        return None

    return Strategy("breakout-retest", "1", 60, rule)


def library() -> dict[str, Callable[..., Strategy]]:
    return {
        "trend-pullback": trend_pullback,
        "liquidity-sweep": liquidity_sweep,
        "breakout-retest": breakout_retest,
    }
