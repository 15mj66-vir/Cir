"""Completed OHLCV bars and strict historical CSV ingestion."""

from __future__ import annotations

import csv
import math
from itertools import pairwise
from pathlib import Path

from pydantic import AwareDatetime, Field, ValidationError, field_validator, model_validator

from .contracts import Contract


class BarCSVError(ValueError):
    """A historical CSV is malformed or fails the canonical OHLCV contract."""


class Bar(Contract):
    time: AwareDatetime
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(ge=0)

    @field_validator("open", "high", "low", "close", "volume")
    @classmethod
    def finite_numbers(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("bar values must be finite")
        return value

    @model_validator(mode="after")
    def coherent(self) -> Bar:
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("bar high/low do not contain open and close")
        if self.low > self.high:
            raise ValueError("bar low cannot exceed high")
        return self


_REQUIRED_COLUMNS = frozenset({"time", "open", "high", "low", "close", "volume"})


def load_bars_csv(path: str | Path) -> list[Bar]:
    """Load completed OHLCV bars from CSV.

    Required columns are time, open, high, low, close and volume. Timestamps
    must be ISO-8601 values with an explicit UTC offset. Additional columns
    (for example symbol or timeframe) are ignored; source/entitlement
    provenance must be tracked separately and is not inferred from a CSV.
    """
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise BarCSVError("CSV is empty or has no header")
            headers = [name.strip().lower() for name in reader.fieldnames]
            if any(not name for name in headers):
                raise BarCSVError("CSV contains a blank column name")
            if len(headers) != len(set(headers)):
                raise BarCSVError("CSV contains duplicate column names")
            missing = sorted(_REQUIRED_COLUMNS - set(headers))
            if missing:
                raise BarCSVError(f"CSV is missing required columns: {', '.join(missing)}")

            bars: list[Bar] = []
            source_lines: list[int] = []
            for row in reader:
                line_number = reader.line_num
                if row is None or None in row:
                    raise BarCSVError(f"line {line_number}: malformed CSV row")
                normalized = {
                    key.strip().lower(): value
                    for key, value in row.items()
                    if key is not None
                }
                payload = {key: normalized.get(key) for key in _REQUIRED_COLUMNS}
                try:
                    bars.append(Bar(**payload))
                except ValidationError as exc:
                    detail = "; ".join(
                        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                        for error in exc.errors()
                    )
                    raise BarCSVError(f"line {line_number}: {detail}") from exc
                source_lines.append(line_number)

    except csv.Error as exc:
        raise BarCSVError(f"malformed CSV: {exc}") from exc

    if not bars:
        raise BarCSVError("CSV contains no data rows")
    for (previous, previous_line), (current, current_line) in pairwise(
        zip(bars, source_lines, strict=True)
    ):
        if current.time <= previous.time:
            raise BarCSVError(
                f"line {current_line}: timestamp must be strictly later than line "
                f"{previous_line}"
            )
    return bars
