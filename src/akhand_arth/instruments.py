"""Instrument master: lot, tick and expiry checks. Values come from a dated exchange/broker file."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic import Field, model_validator

from .contracts import Contract
from .market_data import Venue


class Segment(StrEnum):
    INDEX = "index"
    EQUITY = "equity"
    FUTURE = "future"
    OPTION = "option"


class InstrumentSpec(Contract):
    instrument_id: str = Field(min_length=1)
    venue: Venue
    segment: Segment
    lot_size: int = Field(gt=0)
    tick_size: Decimal = Field(gt=0)
    expiry: date | None = None

    @model_validator(mode="after")
    def derivative_has_expiry(self) -> InstrumentSpec:
        if (self.segment in (Segment.FUTURE, Segment.OPTION)) != (self.expiry is not None):
            raise ValueError("futures and options need an expiry; other segments must not have one")
        return self


class InstrumentMaster:
    def __init__(self, specs: list[InstrumentSpec], source: str, as_of: date) -> None:
        self._specs = {s.instrument_id: s for s in specs}
        if len(self._specs) != len(specs):
            raise ValueError("duplicate instrument id")
        self.source, self.as_of = source, as_of

    @classmethod
    def from_csv(cls, path: str | Path, source: str, as_of: date) -> InstrumentMaster:
        """Columns: instrument_id, venue, segment, lot_size, tick_size, expiry (may be empty)."""
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = [{**r, "expiry": r.get("expiry") or None} for r in csv.DictReader(handle)]
        return cls([InstrumentSpec.model_validate(r) for r in rows], source, as_of)

    def get(self, instrument_id: str) -> InstrumentSpec | None:
        return self._specs.get(instrument_id)

    def problems(
        self, instrument_id: str, lot_size: float, prices: list[float], today: date
    ) -> list[str]:
        """Lot sizes and contracts change, so a master from another day is refused."""
        out = []
        if self.as_of != today:
            out.append("instrument master is not from today")
        spec = self.get(instrument_id)
        if spec is None:
            return [*out, "unknown instrument"]
        if spec.segment is Segment.INDEX:
            out.append("an index cannot be traded directly")
        if spec.expiry and spec.expiry < today:
            out.append("contract has expired")
        if lot_size != spec.lot_size:
            out.append(f"lot size must be {spec.lot_size}")
        if any(Decimal(str(p)) % spec.tick_size for p in prices):
            out.append(f"price is not a multiple of tick {spec.tick_size}")
        return out
