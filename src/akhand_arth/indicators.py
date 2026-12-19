"""Small, dependency-free indicators computed from completed bars only."""
from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from statistics import fmean

from .market_data import Bar


class Regime(StrEnum):
    UP = "trend_up"
    DOWN = "trend_down"
    RANGE = "range"
    UNKNOWN = "unknown"


def sma(values: Sequence[float], n: int) -> float:
    if len(values) < n:
        raise ValueError("not enough values")
    return fmean(values[-n:])


def atr(bars: Sequence[Bar], n: int = 14) -> float:
    """Simple mean of the last n true ranges."""
    if len(bars) < n + 1:
        raise ValueError("not enough bars for ATR")
    window = bars[-n - 1 :]
    return fmean(
        max(b.high, a.close) - min(b.low, a.close) for a, b in zip(window, window[1:], strict=False)
    )


def efficiency_ratio(closes: Sequence[float], n: int = 20) -> float:
    """Kaufman: 1 is a straight line, 0 is pure noise."""
    if len(closes) < n + 1:
        raise ValueError("not enough closes")
    window = closes[-n - 1 :]
    path = sum(abs(b - a) for a, b in zip(window, window[1:], strict=False))
    return abs(window[-1] - window[0]) / path if path else 0.0


def classify_regime(bars: Sequence[Bar], n: int = 20, threshold: float = 0.3) -> Regime:
    if len(bars) < n + 1:
        return Regime.UNKNOWN
    closes = [b.close for b in bars[-n - 1 :]]
    if efficiency_ratio(closes, n) < threshold:
        return Regime.RANGE
    return Regime.UP if closes[-1] > closes[0] else Regime.DOWN
