"""Domain contracts and deterministic assessment for market intelligence.

This module produces research-only market context. It cannot create, approve,
or submit an order.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from itertools import pairwise

from pydantic import Field, field_validator, model_validator

from .bars import Bar
from .contracts import Contract, Stance
from .indicators import Regime, classify_regime, efficiency_ratio
from .market_data import Venue


class MarketBreadth(Contract):
    """Exchange breadth counts for one explicitly identified market snapshot."""

    advancers: int = Field(ge=0)
    decliners: int = Field(ge=0)
    unchanged: int = Field(ge=0)

    @property
    def total(self) -> int:
        return self.advancers + self.decliners + self.unchanged

    @property
    def net_ratio(self) -> float:
        return (
            (self.advancers - self.decliners) / self.total
            if self.total
            else 0.0
        )


class SectorRelativeStrength(Contract):
    sector: str = Field(min_length=1, max_length=80)
    return_pct: float = Field(ge=-100, le=100)


class MarketIntelligenceRequest(Contract):
    """A bounded, timestamped research input; no broker or order fields."""

    instrument_id: str = Field(min_length=1, max_length=100)
    symbol: str = Field(min_length=1, max_length=40)
    venue: Venue
    timeframe: str = Field(min_length=1, max_length=20)
    observed_at: datetime
    bars: list[Bar] = Field(min_length=20, max_length=500)
    breadth: MarketBreadth | None = None
    sector_relative_strength: list[SectorRelativeStrength] = Field(
        default_factory=list, max_length=100
    )
    benchmark_return_pct: float | None = Field(default=None, ge=-100, le=100)
    event_risk: bool = False

    @field_validator("observed_at")
    @classmethod
    def observed_time_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        return value

    @model_validator(mode="after")
    def validate_window(self) -> MarketIntelligenceRequest:
        if any(later.time <= earlier.time for earlier, later in pairwise(self.bars)):
            raise ValueError("bars must be strictly increasing in time")
        if self.bars[-1].time > self.observed_at:
            raise ValueError("bar timestamp cannot be later than observed_at")
        return self


class MarketIntelligenceAssessment(Contract):
    """Auditable market-state summary, always advisory and non-executable."""

    instrument_id: str
    symbol: str
    venue: Venue
    timeframe: str
    observed_at: datetime
    last_bar_at: datetime
    regime: str
    stance: Stance
    efficiency_ratio: float = Field(ge=0, le=1)
    breadth_net_ratio: float | None = Field(default=None, ge=-1, le=1)
    leading_sectors: list[str] = Field(default_factory=list, max_length=5)
    benchmark_return_pct: float | None = None
    event_risk: bool
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]
    warnings: list[str] = Field(default_factory=list)
    advisory_only: bool = True


def assess_market(
    request: MarketIntelligenceRequest,
    *,
    now: datetime,
    max_bar_age: timedelta = timedelta(minutes=15),
) -> MarketIntelligenceAssessment:
    """Build a deterministic regime/breadth summary; stale data lowers eligibility."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if max_bar_age <= timedelta(0):
        raise ValueError("max_bar_age must be positive")

    bars = request.bars
    regime = classify_regime(bars)
    er = efficiency_ratio([bar.close for bar in bars])
    breadth_ratio = request.breadth.net_ratio if request.breadth else None
    leaders = sorted(
        request.sector_relative_strength,
        key=lambda item: (-item.return_pct, item.sector),
    )[:5]
    warnings: list[str] = []
    if now - bars[-1].time > max_bar_age:
        warnings.append("stale bar data")
    if request.breadth is not None and request.breadth.total == 0:
        warnings.append("breadth snapshot has zero constituents")
    if request.event_risk:
        warnings.append("elevated event risk requires scenario review")

    stance = {
        Regime.UP: Stance.BULLISH,
        Regime.DOWN: Stance.BEARISH,
        Regime.RANGE: Stance.NEUTRAL,
    }.get(regime, Stance.ABSTAIN)
    if warnings and "stale bar data" in warnings:
        stance = Stance.ABSTAIN

    confidence = er if stance in {Stance.BULLISH, Stance.BEARISH} else 1 - er
    if breadth_ratio is not None and stance is Stance.BULLISH:
        confidence *= max(0.0, min(1.0, (breadth_ratio + 1) / 2))
    elif breadth_ratio is not None and stance is Stance.BEARISH:
        confidence *= max(0.0, min(1.0, (1 - breadth_ratio) / 2))
    if request.event_risk:
        confidence *= 0.75
    if warnings and "stale bar data" in warnings:
        confidence = 0.0

    evidence = [
        f"{len(bars)} bars; last close {bars[-1].close:g}",
        f"trend efficiency ratio {er:.3f}",
    ]
    if breadth_ratio is not None:
        evidence.append(f"market breadth net ratio {breadth_ratio:+.3f}")
    if leaders:
        evidence.append(
            "strongest sectors: "
            + ", ".join(f"{item.sector} ({item.return_pct:+.2f}%)" for item in leaders)
        )
    if request.benchmark_return_pct is not None:
        evidence.append(f"benchmark return {request.benchmark_return_pct:+.2f}%")

    return MarketIntelligenceAssessment(
        instrument_id=request.instrument_id,
        symbol=request.symbol,
        venue=request.venue,
        timeframe=request.timeframe,
        observed_at=request.observed_at,
        last_bar_at=bars[-1].time,
        regime=regime.value,
        stance=stance,
        efficiency_ratio=er,
        breadth_net_ratio=breadth_ratio,
        leading_sectors=[item.sector for item in leaders],
        benchmark_return_pct=request.benchmark_return_pct,
        event_risk=request.event_risk,
        confidence=max(0.0, min(1.0, confidence)),
        evidence=evidence,
        warnings=warnings,
    )
