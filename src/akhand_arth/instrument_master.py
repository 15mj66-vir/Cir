"""CSV instrument-master ingestion, contract checks and expiry validation."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TextIO

from akhand_arth.india_market_costs import InstrumentSpec, MarketContractError


class InstrumentMasterError(ValueError):
    "Raised for malformed, duplicate, or out-of-date instrument master rows."


@dataclass(frozen=True)
class InstrumentMaster:
    instruments: dict[str, InstrumentSpec]
    source_name: str
    imported_at: datetime

    def __post_init__(self) -> None:
        if self.imported_at.tzinfo is None or self.imported_at.utcoffset() is None:
            raise InstrumentMasterError("imported_at must be timezone-aware")
        if not self.source_name.strip():
            raise InstrumentMasterError("source_name is required")
        if not self.instruments:
            raise InstrumentMasterError("instrument master cannot be empty")

    def get(self, instrument_id: str, *, as_of: date) -> InstrumentSpec:
        try:
            spec = self.instruments[instrument_id]
        except KeyError as exc:
            raise InstrumentMasterError(f"unknown instrument_id: {instrument_id}") from exc
        if as_of < spec.effective_from:
            raise InstrumentMasterError(f"instrument is not effective: {instrument_id}")
        return spec

    def validate_order(
        self,
        instrument_id: str,
        *,
        quantity_lots: int,
        limit_price: float,
        as_of: date,
    ) -> InstrumentSpec:
        spec = self.get(instrument_id, as_of=as_of)
        if quantity_lots <= 0:
            raise InstrumentMasterError("quantity_lots must be positive")
        if not math.isfinite(limit_price) or limit_price <= 0:
            raise InstrumentMasterError("limit_price must be positive and finite")
        ticks = limit_price / spec.tick_size
        if not math.isclose(ticks, round(ticks), rel_tol=0.0, abs_tol=1e-8):
            raise InstrumentMasterError("limit_price is not aligned to instrument tick_size")
        return spec


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise InstrumentMasterError(f"invalid {field}: expected YYYY-MM-DD") from exc


def load_instrument_master_csv(
    source: str | Path | TextIO,
    *,
    imported_at: datetime,
    source_name: str,
) -> InstrumentMaster:
    """Load a normalized CSV; source-specific NSE/BSE/MCX files need a mapping adapter."""
    if imported_at.tzinfo is None or imported_at.utcoffset() is None:
        raise InstrumentMasterError("imported_at must be timezone-aware")
    close_after = False
    if hasattr(source, "read"):
        stream = source
    else:
        stream = Path(source).open("r", encoding="utf-8-sig", newline="")
        close_after = True
    required = {
        "instrument_id",
        "exchange",
        "segment",
        "symbol",
        "currency",
        "lot_size",
        "contract_multiplier",
        "tick_size",
        "effective_from",
        "verified_at",
        "source",
    }
    parsed: dict[str, InstrumentSpec] = {}
    try:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            missing = sorted(required - set(reader.fieldnames or []))
            raise InstrumentMasterError(f"CSV missing required columns: {missing}")
        for line_number, row in enumerate(reader, start=2):
            try:
                instrument_id = row["instrument_id"].strip()
                if not instrument_id:
                    raise InstrumentMasterError("instrument_id is empty")
                if instrument_id in parsed:
                    raise InstrumentMasterError(f"duplicate instrument_id: {instrument_id}")
                verified_at = datetime.fromisoformat(row["verified_at"])
                parsed[instrument_id] = InstrumentSpec(
                    instrument_id=instrument_id,
                    exchange=row["exchange"].strip(),
                    segment=row["segment"].strip(),
                    symbol=row["symbol"].strip(),
                    currency=row["currency"].strip(),
                    lot_size=int(row["lot_size"]),
                    contract_multiplier=float(row["contract_multiplier"]),
                    tick_size=float(row["tick_size"]),
                    effective_from=_parse_date(row["effective_from"], "effective_from"),
                    source=row["source"].strip(),
                    verified_at=verified_at,
                )
            except (KeyError, TypeError, ValueError, MarketContractError) as exc:
                raise InstrumentMasterError(f"invalid CSV row {line_number}: {exc}") from exc
    finally:
        if close_after:
            stream.close()
    return InstrumentMaster(parsed, source_name, imported_at)
