from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import Field, model_validator

from .bars import Bar
from .contracts import Contract


class Timeframe(StrEnum):
    TICK = "tick"
    SECOND = "second"
    M1 = "1m"
    M2 = "2m"
    M5 = "5m"
    M10 = "10m"
    M15 = "15m"
    M30 = "30m"
    M45 = "45m"
    H1 = "1h"
    H2 = "2h"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    HALF_YEARLY = "half_yearly"
    YEARLY = "yearly"
    MULTI_YEAR = "multi_year"


class TimeframeLevels(Contract):
    timeframe: Timeframe
    as_of: datetime
    close: float = Field(gt=0)
    previous_high: float = Field(gt=0)
    previous_low: float = Field(gt=0)
    previous_close: float = Field(gt=0)
    rolling_high: float = Field(gt=0)
    rolling_low: float = Field(gt=0)
    pivot: float = Field(gt=0)
    resistance_1: float = Field(gt=0)
    support_1: float = Field(gt=0)
    distance_to_pivot_bps: float
    distance_to_rolling_high_bps: float
    distance_to_rolling_low_bps: float


class MultiTimeframeReport(Contract):
    instrument_id: str = Field(min_length=1)
    generated_at: datetime
    lookback: int = Field(ge=2)
    levels: list[TimeframeLevels]

    @model_validator(mode="after")
    def unique_timeframes(self) -> MultiTimeframeReport:
        names = [item.timeframe for item in self.levels]
        if len(names) != len(set(names)):
            raise ValueError("timeframes must be unique")
        return self


def _distance_bps(price: float, level: float) -> float:
    return (price - level) / level * 10_000


def calculate_timeframe_levels(
    timeframe: Timeframe,
    bars: Sequence[Bar],
    lookback: int = 20,
) -> TimeframeLevels:
    """Calculate levels from completed, strictly increasing bars.

    Previous candle and classic pivots use the penultimate candle. The rolling
    range uses the last lookback completed candles including the latest close.
    The caller owns exchange-session and calendar correctness.
    """
    if lookback < 2:
        raise ValueError("lookback must be at least 2")
    if len(bars) < lookback + 1:
        raise ValueError(f"{timeframe.value} requires at least {lookback + 1} completed bars")
    if any(b.time <= a.time for a, b in zip(bars, bars[1:], strict=False)):
        raise ValueError("bars must be strictly increasing in time")

    previous = bars[-2]
    current = bars[-1]
    window = bars[-lookback:]
    pivot = (previous.high + previous.low + previous.close) / 3
    resistance = 2 * pivot - previous.low
    support = 2 * pivot - previous.high
    rolling_high = max(bar.high for bar in window)
    rolling_low = min(bar.low for bar in window)
    return TimeframeLevels(
        timeframe=timeframe,
        as_of=current.time,
        close=current.close,
        previous_high=previous.high,
        previous_low=previous.low,
        previous_close=previous.close,
        rolling_high=rolling_high,
        rolling_low=rolling_low,
        pivot=pivot,
        resistance_1=resistance,
        support_1=support,
        distance_to_pivot_bps=_distance_bps(current.close, pivot),
        distance_to_rolling_high_bps=_distance_bps(current.close, rolling_high),
        distance_to_rolling_low_bps=_distance_bps(current.close, rolling_low),
    )


def build_multi_timeframe_report(
    instrument_id: str,
    bars_by_timeframe: Mapping[Timeframe, Sequence[Bar]],
    *,
    lookback: int = 20,
    generated_at: datetime | None = None,
) -> MultiTimeframeReport:
    """Build a report from caller-supplied, completed timeframe candles."""
    if not instrument_id.strip():
        raise ValueError("instrument_id is required")
    if not bars_by_timeframe:
        raise ValueError("at least one timeframe is required")
    levels = [
        calculate_timeframe_levels(timeframe, bars, lookback)
        for timeframe, bars in bars_by_timeframe.items()
    ]
    return MultiTimeframeReport(
        instrument_id=instrument_id,
        generated_at=generated_at or datetime.now().astimezone(),
        lookback=lookback,
        levels=levels,
    )
