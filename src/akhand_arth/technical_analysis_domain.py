"""Deterministic technical-analysis features from completed OHLCV bars.

Outputs are analytical features, not trade instructions or execution signals.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import pairwise

from pydantic import Field, field_validator, model_validator

from .bars import Bar
from .contracts import Contract, Stance
from .indicators import Regime, atr, classify_regime, efficiency_ratio, sma
from .market_data import Venue


class TechnicalAnalysisRequest(Contract):
    instrument_id: str = Field(min_length=1, max_length=100)
    symbol: str = Field(min_length=1, max_length=40)
    venue: Venue
    timeframe: str = Field(min_length=1, max_length=20)
    observed_at: datetime
    bars: list[Bar] = Field(min_length=51, max_length=1000)
    volume_multiple: float = Field(default=1.5, ge=1.0, le=10.0)

    @field_validator("observed_at")
    @classmethod
    def observation_time_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        return value

    @model_validator(mode="after")
    def validate_bars(self) -> TechnicalAnalysisRequest:
        if any(later.time <= earlier.time for earlier, later in pairwise(self.bars)):
            raise ValueError("bars must be strictly increasing in time")
        if self.bars[-1].time > self.observed_at:
            raise ValueError("bar timestamp cannot be later than observed_at")
        return self


class TechnicalAnalysisAssessment(Contract):
    instrument_id: str
    symbol: str
    venue: Venue
    timeframe: str
    observed_at: datetime
    last_bar_at: datetime
    regime: str
    stance: Stance
    sma20: float
    sma50: float
    atr14: float
    efficiency_ratio20: float = Field(ge=0, le=1)
    breakout_candidate: str
    volume_confirmed: bool
    volume_ratio: float = Field(ge=0)
    setup_label: str
    warnings: list[str] = Field(default_factory=list)
    advisory_only: bool = True


def assess_technical(
    request: TechnicalAnalysisRequest,
    *,
    now: datetime,
    max_bar_age: timedelta = timedelta(minutes=15),
) -> TechnicalAnalysisAssessment:
    """Calculate completed-bar trend, volatility and 20-bar range breakout context."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if max_bar_age <= timedelta(0):
        raise ValueError("max_bar_age must be positive")

    bars = request.bars
    closes = [bar.close for bar in bars]
    regime = classify_regime(bars)
    er = efficiency_ratio(closes, 20)
    average_volume = sum(bar.volume for bar in bars[-21:-1]) / 20
    volume_ratio = bars[-1].volume / average_volume if average_volume > 0 else 0.0
    prior_high = max(bar.high for bar in bars[-21:-1])
    prior_low = min(bar.low for bar in bars[-21:-1])
    if bars[-1].close > prior_high:
        breakout = "up"
    elif bars[-1].close < prior_low:
        breakout = "down"
    else:
        breakout = "none"
    volume_confirmed = breakout != "none" and volume_ratio >= request.volume_multiple
    setup_label = (
        f"breakout_{breakout}_volume_confirmed"
        if volume_confirmed
        else f"breakout_{breakout}_unconfirmed"
        if breakout != "none"
        else "no_20_bar_breakout"
    )

    warnings: list[str] = []
    if now - bars[-1].time > max_bar_age:
        warnings.append("stale bar data")
    if average_volume <= 0:
        warnings.append("prior 20-bar average volume is zero")
    if warnings and "stale bar data" in warnings:
        stance = Stance.ABSTAIN
    else:
        stance = {
            Regime.UP: Stance.BULLISH,
            Regime.DOWN: Stance.BEARISH,
            Regime.RANGE: Stance.NEUTRAL,
        }.get(regime, Stance.ABSTAIN)

    return TechnicalAnalysisAssessment(
        instrument_id=request.instrument_id,
        symbol=request.symbol,
        venue=request.venue,
        timeframe=request.timeframe,
        observed_at=request.observed_at,
        last_bar_at=bars[-1].time,
        regime=regime.value,
        stance=stance,
        sma20=sma(closes, 20),
        sma50=sma(closes, 50),
        atr14=atr(bars, 14),
        efficiency_ratio20=er,
        breakout_candidate=breakout,
        volume_confirmed=volume_confirmed,
        volume_ratio=volume_ratio,
        setup_label=setup_label,
        warnings=warnings,
    )
