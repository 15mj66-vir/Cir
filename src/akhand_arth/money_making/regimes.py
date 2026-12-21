"""Market regime: five trend states and three volatility states, from closed bars only."""

from __future__ import annotations

from enum import StrEnum

from .features import Series


class Trend(StrEnum):
    STRONG_BULL = "strong_bull"
    BULL = "bull"
    SIDEWAYS = "sideways"
    BEAR = "bear"
    STRONG_BEAR = "strong_bear"


class Volatility(StrEnum):
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


def trend_at(s: Series, i: int) -> Trend | None:
    c = s.close[i]
    e50, e200, adx = s.ind["ema50"][i], s.ind["ema200"][i], s.ind["adx"][i]
    if e200 != e200 or adx != adx:
        return None
    if c > e50 > e200:
        return Trend.STRONG_BULL if adx >= 25 else Trend.BULL
    if c < e50 < e200:
        return Trend.STRONG_BEAR if adx >= 25 else Trend.BEAR
    return Trend.SIDEWAYS


def volatility_at(s: Series, i: int) -> Volatility | None:
    r = s.ind["atr_pct_rank"][i]
    if r != r:
        return None
    return Volatility.HIGH if r >= 0.8 else Volatility.LOW if r <= 0.2 else Volatility.NORMAL


def market_trend(market: Series, day) -> Trend | None:
    """Trend of the market proxy on the last bar on or before `day`."""
    i = market.index_on_or_before(day)
    return None if i is None else trend_at(market, i)
