"""Validated, provider-neutral market-data contracts.

These contracts do not imply a live or licensed exchange feed is connected.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from itertools import pairwise
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return value


class Venue(StrEnum):
    NSE = "NSE"
    BSE = "BSE"
    MCX = "MCX"
    SIMULATED = "SIMULATED"


class Instrument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    instrument_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    venue: Venue
    asset_class: str = Field(min_length=1)
    currency: str = Field(default="INR", min_length=3, max_length=3)


class EventType(StrEnum):
    TRADE = "trade"
    QUOTE = "quote"
    DEPTH = "depth"


class EventMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    instrument_id: str = Field(min_length=1)
    venue: Venue
    source_id: str = Field(min_length=1)
    sequence_id: int = Field(ge=0, strict=True)
    event_time: datetime
    received_at: datetime
    schema_version: str = "1.0"
    provenance: Literal["exchange", "vendor", "synthetic"] = "synthetic"
    entitled: bool = Field(
        default=False,
        strict=True,
        description="True only when the licence was verified",
    )

    @field_validator("event_time", "received_at")
    @classmethod
    def timestamps_must_be_aware(cls, value: datetime) -> datetime:
        return _aware(value)

    @model_validator(mode="after")
    def received_after_event(self) -> EventMetadata:
        if self.received_at < self.event_time:
            raise ValueError("received_at cannot precede event_time")
        return self

    def assert_signal_eligible(
        self, *, now: datetime, max_age: timedelta
    ) -> None:
        """Fail closed unless this event is fresh, entitled and non-synthetic.

        This is a signal-input gate, not proof of exchange authenticity or
        sequence continuity; callers must validate those source-specific
        properties separately.
        """
        _aware(now)
        if not isinstance(max_age, timedelta):
            raise ValueError("max_age must be a timedelta")
        if max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        if self.provenance == "synthetic":
            raise ValueError("synthetic market data cannot qualify a signal")
        if not self.entitled:
            raise ValueError("market-data entitlement is not verified")
        if self.event_time > now or self.received_at > now:
            raise ValueError("market-data timestamps cannot be in the future")
        if now - self.event_time > max_age:
            raise ValueError("market data is stale")


class TradeEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    metadata: EventMetadata
    event_type: Literal[EventType.TRADE] = EventType.TRADE
    price: float = Field(gt=0)
    quantity: float = Field(gt=0)
    aggressor_side: Literal["buy", "sell", "unknown"] = "unknown"


class QuoteEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    metadata: EventMetadata
    event_type: Literal[EventType.QUOTE] = EventType.QUOTE
    bid_price: float = Field(gt=0)
    bid_quantity: float = Field(ge=0)
    ask_price: float = Field(gt=0)
    ask_quantity: float = Field(ge=0)

    @model_validator(mode="after")
    def valid_market(self) -> QuoteEvent:
        if self.bid_price > self.ask_price:
            raise ValueError("bid_price cannot exceed ask_price")
        return self


class DepthLevel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    price: float = Field(gt=0)
    quantity: float = Field(ge=0)


class DepthSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    metadata: EventMetadata
    event_type: Literal[EventType.DEPTH] = EventType.DEPTH
    bids: list[DepthLevel] = Field(default_factory=list)
    asks: list[DepthLevel] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_book(self) -> DepthSnapshot:
        if any(a.price >= b.price for b, a in pairwise(self.bids)):
            raise ValueError("bid levels must be sorted descending")
        if any(a.price >= b.price for a, b in pairwise(self.asks)):
            raise ValueError("ask levels must be sorted ascending")
        if self.bids and self.asks and self.bids[0].price > self.asks[0].price:
            raise ValueError("best bid cannot exceed best ask")
        return self


MarketEvent = TradeEvent | QuoteEvent | DepthSnapshot


def event_sort_key(event: MarketEvent) -> tuple[datetime, int, str]:
    """Stable ordering for deterministic replay of a captured event window."""
    meta = event.metadata
    return (meta.event_time.astimezone(UTC), meta.sequence_id, meta.source_id)
