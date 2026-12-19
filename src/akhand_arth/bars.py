"""Completed OHLCV bars."""

from __future__ import annotations

import csv
from itertools import pairwise
from pathlib import Path

from pydantic import AwareDatetime, Field, model_validator

from .contracts import Contract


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


def load_bars_csv(path: str | Path) -> list[Bar]:
    """Columns: time (ISO 8601 with UTC offset), open, high, low, close, volume."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        bars = [Bar(**{k.strip().lower(): v for k, v in r.items()}) for r in csv.DictReader(handle)]
    if any(b.time <= a.time for a, b in pairwise(bars)):
        raise ValueError("bars must be strictly increasing in time")
    return bars
