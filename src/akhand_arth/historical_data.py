"""Auditable historical OHLCV CSV ingestion with fail-closed validation.

This adapter reads user/vendor-provided files only. It does not scrape exchanges,
create synthetic history, infer missing bars, or assert that data is licensed.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .bars import Bar


@dataclass(frozen=True)
class HistoricalDataProvenance:
    source_name: str
    source_kind: str
    entitled: bool
    timezone_name: str
    instrument_id: str
    interval: timedelta
    expected_interval: timedelta | None = None

    def __post_init__(self) -> None:
        if not self.source_name.strip() or not self.instrument_id.strip():
            raise ValueError("source_name and instrument_id are required")
        if self.source_kind not in {"exchange", "broker", "licensed_vendor", "user_file"}:
            raise ValueError("unsupported historical source_kind")
        if self.interval.total_seconds() <= 0:
            raise ValueError("interval must be positive")
        if self.expected_interval is not None and self.expected_interval.total_seconds() <= 0:
            raise ValueError("expected_interval must be positive")


@dataclass
class HistoricalValidationReport:
    eligible_for_research: bool
    eligible_for_signal: bool
    rows_read: int
    bars_accepted: int
    duplicate_timestamps: list[str] = field(default_factory=list)
    out_of_order_timestamps: list[str] = field(default_factory=list)
    missing_intervals: list[tuple[str, str]] = field(default_factory=list)
    invalid_rows: list[tuple[int, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sha256: str = ""


@dataclass(frozen=True)
class HistoricalDataResult:
    bars: tuple[Bar, ...]
    provenance: HistoricalDataProvenance
    report: HistoricalValidationReport


_REQUIRED_COLUMNS = {"time", "open", "high", "low", "close", "volume"}


def load_historical_csv(
    path: str | Path,
    *,
    provenance: HistoricalDataProvenance,
    max_rows: int = 5_000_000,
    gap_tolerance: timedelta | None = None,
) -> HistoricalDataResult:
    """Load and validate a CSV without repairing or silently dropping bad records.

    Timestamps must be ISO-8601 with an explicit UTC offset. Rows with invalid
    values are reported and excluded from the accepted series. Any invalid row,
    duplicate, ordering fault, or gap prevents signal eligibility. Unentitled
    files may be used for exploratory research but never for signal eligibility.
    """
    if max_rows <= 0:
        raise ValueError("max_rows must be positive")
    source_path = Path(path)
    raw_bytes = source_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    report = HistoricalValidationReport(
        eligible_for_research=True,
        eligible_for_signal=False,
        rows_read=0,
        bars_accepted=0,
        sha256=digest,
    )
    accepted: list[Bar] = []
    seen: set[datetime] = set()
    previous: datetime | None = None

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        report.invalid_rows.append((0, "file is not valid UTF-8"))
        report.eligible_for_research = False
        return HistoricalDataResult((), provenance, report)

    reader = csv.DictReader(io.StringIO(text))
    columns = {str(name).strip().lower() for name in (reader.fieldnames or [])}
    missing = sorted(_REQUIRED_COLUMNS - columns)
    if missing:
        report.invalid_rows.append((1, "missing required columns: " + ", ".join(missing)))
        report.eligible_for_research = False
        return HistoricalDataResult((), provenance, report)

    for line_number, raw in enumerate(reader, start=2):
        report.rows_read += 1
        if report.rows_read > max_rows:
            report.invalid_rows.append((line_number, f"row limit exceeded ({max_rows})"))
            break
        normalized = {
            str(key).strip().lower(): (value.strip() if isinstance(value, str) else value)
            for key, value in raw.items()
            if key is not None
        }
        try:
            values = {key: normalized[key] for key in _REQUIRED_COLUMNS}
            for key in ("open", "high", "low", "close", "volume"):
                number = float(values[key])
                if not math.isfinite(number):
                    raise ValueError(f"{key} must be finite")
                if key == "volume" and number < 0:
                    raise ValueError("volume cannot be negative")
                if key != "volume" and number <= 0:
                    raise ValueError(f"{key} must be positive")
                values[key] = number
            bar = Bar.model_validate(values)
        except (KeyError, TypeError, ValueError) as exc:
            report.invalid_rows.append((line_number, str(exc)))
            continue

        if bar.time in seen:
            report.duplicate_timestamps.append(bar.time.isoformat())
            continue
        seen.add(bar.time)
        if previous is not None:
            if bar.time < previous:
                report.out_of_order_timestamps.append(bar.time.isoformat())
            elif provenance.expected_interval is not None:
                delta = bar.time - previous
                tolerance = gap_tolerance or timedelta(seconds=1)
                if delta > provenance.expected_interval + tolerance:
                    report.missing_intervals.append((previous.isoformat(), bar.time.isoformat()))
        previous = bar.time
        accepted.append(bar)

    report.bars_accepted = len(accepted)
    if report.rows_read == 0:
        report.invalid_rows.append((1, "CSV contains no data rows"))
    if not provenance.entitled:
        report.warnings.append("source entitlement is not verified")
    if provenance.source_kind == "user_file":
        report.warnings.append(
            "user-supplied file provenance; verify source and redistribution rights"
        )
    report.eligible_for_research = (
        bool(accepted)
        and not report.invalid_rows
        and not report.duplicate_timestamps
        and not report.out_of_order_timestamps
    )
    report.eligible_for_signal = (
        report.eligible_for_research
        and provenance.entitled
        and not report.duplicate_timestamps
        and not report.out_of_order_timestamps
        and not report.missing_intervals
    )
    return HistoricalDataResult(tuple(accepted), provenance, report)
