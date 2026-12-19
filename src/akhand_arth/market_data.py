"""Canonical market events, bars, order book and fail-closed data-quality checks."""
from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .contracts import Contract, Side


class Origin(StrEnum):
    LIVE = "live"
    HISTORICAL = "historical"
    SYNTHETIC = "synthetic"


class Event(Contract):
    venue: str
    instrument: str
    source_id: str
    origin: Origin
    entitled: bool = Field(description="True only when the data licence was verified")
    sequence: int = Field(ge=0)
    exchange_time: AwareDatetime
    receive_time: AwareDatetime


class Trade(Event):
    kind: Literal["trade"] = "trade"
    price: float = Field(gt=0)
    size: float = Field(gt=0)
    aggressor: Side | None = None


class Level(Contract):
    price: float = Field(gt=0)
    size: float = Field(gt=0)


class Book(Event):
    """Full depth snapshot, best level first."""

    kind: Literal["book"] = "book"
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @model_validator(mode="after")
    def levels_sorted(self) -> Book:
        bids, asks = [x.price for x in self.bids], [x.price for x in self.asks]
        if bids != sorted(set(bids), reverse=True) or asks != sorted(set(asks)):
            raise ValueError("book levels must be unique and ordered best first")
        return self


class Bar(Contract):
    time: AwareDatetime
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(ge=0)

    @model_validator(mode="after")
    def coherent(self) -> Bar:
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("bar high/low do not contain open and close")
        return self


@dataclass
class QualityReport:
    reasons: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return not self.reasons


def check_events(
    events: Iterable[Event],
    now: datetime,
    max_age: timedelta,
    allow_origins: frozenset[Origin] = frozenset({Origin.LIVE}),
    clock_tolerance: timedelta = timedelta(seconds=1),
) -> QualityReport:
    """Any problem makes the stream ineligible for a proposal."""
    items = list(events)
    if not items:
        return QualityReport(["no market data"])
    reasons: set[str] = set()
    last: dict[tuple[str, str, str], int] = {}
    newest: dict[tuple[str, str, str], datetime] = {}
    for e in items:
        key = (e.source_id, e.venue, e.instrument)
        if e.origin not in allow_origins:
            reasons.add(f"origin not allowed: {e.origin}")
        if not e.entitled:
            reasons.add("data entitlement not verified")
        if e.exchange_time > now + clock_tolerance:
            reasons.add("event is dated in the future")
        if key in last:
            if e.sequence <= last[key]:
                reasons.add("duplicate or out-of-order sequence")
            elif e.sequence > last[key] + 1:
                reasons.add("sequence gap")
        last[key] = e.sequence
        newest[key] = max(newest.get(key, e.exchange_time), e.exchange_time)
        if isinstance(e, Book):
            if not e.bids or not e.asks:
                reasons.add("one-sided book")
            elif e.bids[0].price >= e.asks[0].price:
                reasons.add("crossed or locked book")
    if any(now - t > max_age for t in newest.values()):
        reasons.add("stale data")
    return QualityReport(sorted(reasons))


def load_bars_csv(path: str | Path) -> list[Bar]:
    """Columns: time (ISO 8601 with UTC offset), open, high, low, close, volume."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        bars = [Bar(**{k.strip().lower(): v for k, v in r.items()}) for r in csv.DictReader(handle)]
    if any(b.time <= a.time for a, b in zip(bars, bars[1:], strict=False)):
        raise ValueError("bars must be strictly increasing in time")
    return bars
